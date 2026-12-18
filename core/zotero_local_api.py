"""Read a running Zotero through its local HTTP API (+ Better BibTeX JSON-RPC). READ ONLY.

Checked against the official documentation on 2026-12-02:
  * Zotero local API  https://www.zotero.org/support/dev/web_api/v3/local_api
      - base URL http://localhost:23119/api/ , user ID 0 = the logged-in user
      - must be switched on in Zotero: Settings -> Advanced ->
        "Allow other applications on this computer to communicate with Zotero";
        otherwise every request answers 403 Forbidden
      - same JSON as Web API v3; results are not paginated by default (limit/start still work)
      - <prefix>/items/<key>/file/view/url returns the attachment's file:// URL as plain text
      - writes exist only in Zotero 10+ and need a key approved by the user: this module never
        sends anything but GET (Zotero API) and the read-only BBT lookup below
  * Better BibTeX JSON-RPC  https://retorque.re/zotero-better-bibtex/exporting/json-rpc/
      - POST http://localhost:23119/better-bibtex/json-rpc, JSON-RPC 2.0 body
      - api.ready() -> {betterbibtex, zotero} versions
      - item.citationkey(["[libraryID:]itemKey", ...]) -> {key: citekey}. The page does not say
        whether the answer's keys carry the "libraryID:" prefix, so both forms are accepted.
      - item.attachments() is NOT used: its return value is undocumented ("any"); PDF paths come
        from the Zotero API file/view/url endpoint instead.
NOT verified on a real Zotero (cloud session): whether GET answers carry Last-Modified-Version (it is
stored when present, never required) and the exact attachment JSON of the local API.
"""

import os
from typing import Dict, Iterable, List, Optional, Tuple

import requests

from core.zotero_models import (NEVER_ITEMS, ZoteroAttachment, ZoteroCollection, ZoteroItem,
                                descendants, file_url_to_path)

DEFAULT_BASE_URL = "http://127.0.0.1:23119"
PAGE = 100

# connection states (event codes for ui/classic_tools.py; no UI text here)
READY_BBT = "zotero_ready_bbt"           # Zotero + Better BibTeX ready
READY_NO_BBT = "zotero_ready_no_bbt"     # Zotero ready, no Better BibTeX
FORBIDDEN = "zotero_forbidden"           # Zotero runs but the local API setting is off (403)
OFFLINE = "zotero_offline"               # nothing answers on the port (Zotero closed)


class ZoteroForbidden(Exception):
    """403: 'Allow other applications on this computer to communicate with Zotero' is off."""


class ZoteroLocalClient:
    def __init__(self, base_url: str = DEFAULT_BASE_URL, library: str = "users/0", timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.library = library.strip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.trust_env = False     # localhost only: never route through a system proxy
        self.library_version: Optional[int] = None
        self.has_bbt: Optional[bool] = None

    # ---------------------------------------------------------------- HTTP
    def _get(self, path: str, params: Optional[dict] = None) -> requests.Response:
        r = self.session.get(f"{self.base_url}/api/{self.library}/{path.lstrip('/')}",
                             params=params, timeout=self.timeout,
                             headers={"Zotero-API-Version": "3"})
        if r.status_code == 403:
            raise ZoteroForbidden()
        r.raise_for_status()
        v = r.headers.get("Last-Modified-Version")
        if v and v.isdigit():
            self.library_version = int(v)
        return r

    def _get_all(self, path: str, params: Optional[dict] = None) -> List[dict]:
        out, start = [], 0
        while True:
            page = self._get(path, {**(params or {}), "format": "json", "limit": PAGE, "start": start}).json()
            out.extend(page)
            if len(page) < PAGE:
                return out
            start += PAGE

    def _rpc(self, method: str, params: list):
        r = self.session.post(f"{self.base_url}/better-bibtex/json-rpc", timeout=self.timeout,
                              json={"jsonrpc": "2.0", "method": method, "params": params, "id": 1},
                              headers={"Accept": "application/json"})
        r.raise_for_status()
        body = r.json()
        if "error" in body:
            raise RuntimeError(f"BBT {method}: {body['error']}")
        return body.get("result")

    # ---------------------------------------------------------------- status
    def status(self) -> str:
        try:
            self._get("collections", {"limit": 1, "format": "json"})
        except ZoteroForbidden:
            return FORBIDDEN
        except (requests.ConnectionError, requests.Timeout):
            return OFFLINE
        except requests.HTTPError:
            return OFFLINE
        try:
            ready = self._rpc("api.ready", [])
            self.has_bbt = bool(ready)
        except Exception:
            self.has_bbt = False
        return READY_BBT if self.has_bbt else READY_NO_BBT

    # ---------------------------------------------------------------- reads
    def list_collections(self) -> List[ZoteroCollection]:
        out = []
        for c in self._get_all("collections"):
            d = c.get("data", c)
            parent = d.get("parentCollection") or None   # false for top-level collections
            out.append(ZoteroCollection(key=d["key"], name=d.get("name", ""), parent_key=parent,
                                        library_id=(c.get("library") or {}).get("id", 0)))
        return out

    def collection_items(self, collection_key: str, include_subcollections: bool = True
                         ) -> Tuple[List[ZoteroItem], List[str]]:
        """(academic items with attachments + citekeys, keys of skipped non-academic items)."""
        keys = [collection_key]
        if include_subcollections:
            keys = descendants(self.list_collections(), collection_key)
        raw: Dict[str, dict] = {}
        for k in keys:
            for it in self._get_all(f"collections/{k}/items/top"):
                raw[it["key"]] = it
        items, skipped = [], []
        for it in raw.values():
            item = _item_from_json(it)
            if item.item_type in NEVER_ITEMS or not item.is_academic:
                skipped.append(item.key)
                continue
            item.attachments = self._attachments(item.key)
            items.append(item)
        self._fill_citekeys(items)
        return items, skipped

    def _attachments(self, item_key: str) -> List[ZoteroAttachment]:
        out = []
        for ch in self._get_all(f"items/{item_key}/children"):
            d = ch.get("data", {})
            if d.get("itemType") != "attachment" or d.get("linkMode") == "linked_url":
                continue
            att = ZoteroAttachment(key=d.get("key", ch.get("key")), filename=d.get("filename", ""),
                                   content_type=d.get("contentType", ""), link_mode=d.get("linkMode", ""),
                                   title=d.get("title", ""), tags=[t.get("tag", "") for t in d.get("tags", [])])
            if att.is_pdf:
                try:
                    url = self._get(f"items/{att.key}/file/view/url").text
                    att.path = file_url_to_path(url)
                except requests.HTTPError:
                    att.problem = "FILE_MISSING_ON_DISK"   # Zotero knows the item, not the file
                if att.path and not os.path.isfile(att.path):
                    att.problem, att.path = "FILE_MISSING_ON_DISK", None   # e.g. OneDrive online-only
                if not att.filename and att.path:
                    att.filename = att.path.replace("\\", "/").rsplit("/", 1)[-1]
            out.append(att)
        return out

    def _fill_citekeys(self, items: Iterable[ZoteroItem]) -> None:
        items = list(items)
        if not items or self.has_bbt is False:
            return
        try:
            result = self._rpc("item.citationkey", [[i.key for i in items]]) or {}
            self.has_bbt = True
        except Exception:
            self.has_bbt = False
            return
        keys = {str(k).split(":")[-1]: v for k, v in result.items() if v}
        for i in items:
            i.citekey_bbt = keys.get(i.key, "")


    def item_state(self, item_key: str) -> str:
        """'present' / 'trashed' (in Zotero's trash) / 'gone' (deleted or unknown)."""
        try:
            d = self._get(f"items/{item_key}", {"format": "json"}).json().get("data", {})
        except requests.HTTPError:
            return "gone"
        return "trashed" if d.get("deleted") else "present"


def _item_from_json(it: dict) -> ZoteroItem:
    d = it.get("data", it)
    return ZoteroItem(
        key=d.get("key", it.get("key")),
        item_type=d.get("itemType", ""),
        version=int(d.get("version", it.get("version", 0)) or 0),
        library_id=(it.get("library") or {}).get("id", 0),
        title=d.get("title", ""),
        creators=d.get("creators", []),
        date=d.get("date", "") or (it.get("meta") or {}).get("parsedDate", ""),
        doi=d.get("DOI", ""),
        journal=d.get("publicationTitle") or d.get("proceedingsTitle") or d.get("bookTitle")
        or d.get("institution") or d.get("university") or d.get("publisher") or "",
        extra=d.get("extra", ""),
        citekey_field=d.get("citationKey", ""),
    )
