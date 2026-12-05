"""Send kept papers + the user's notes to the online Zotero library (FB-68). No UI text.

Zotero Web API v3, write requests (zotero.org/support/dev/web_api/v3/write_requests, read 2026-12-04):
  POST https://api.zotero.org/users/<userID>/items, a JSON array of at most 50 objects, headers
  Zotero-API-Key, Zotero-API-Version: 3, Content-Type: application/json and a fresh 32-character
  Zotero-Write-Token per request. A child note created in the same request comes after its parent and
  names the parent's locally created 8-character key (alphabet 23456789ABCDEFGHIJKLMNPQRSTUVWXYZ) in
  parentItem. The answer is 200 with {successful, unchanged, failed} keyed by array index; 403 = key
  without write access, 413 = too many items, 429 / 503 with Retry-After, and a Backoff header on any
  answer ask the client to wait.
Papers sent once are remembered by DOI / id (scout_prefs "zotero_pushed") and not sent twice.
Processing code only emits event codes + numbers; the key is never logged.
"""

from __future__ import annotations

import html
import json
import secrets
import time
from typing import Callable, Dict, List, Optional

import requests

from core import scout_store as store

API = "https://api.zotero.org"
BATCH = 50                 # objects per POST (documented maximum)
KEY_ALPHABET = "23456789ABCDEFGHIJKLMNPQRSTUVWXYZ"
PUSHED_PREF = "zotero_pushed"
StatusFn = Optional[Callable[[str, dict], None]]


class ZoteroPushError(Exception):
    def __init__(self, code: str, status: int = 0):
        super().__init__(code)
        self.code = code        # zp_forbidden / zp_rate_limited / zp_http / zp_network / zp_no_user
        self.status = status


def _emit(on_status: StatusFn, code: str, **params) -> None:
    if on_status:
        on_status(code, params)


def local_key() -> str:
    return "".join(secrets.choice(KEY_ALPHABET) for _ in range(8))


def pushed_ids() -> set:
    try:
        return set(json.loads(store.get_pref(PUSHED_PREF) or "[]"))
    except ValueError:
        return set()


def _mark_pushed(ids: List[str]) -> None:
    store.set_pref(PUSHED_PREF, json.dumps(sorted(pushed_ids() | set(ids))))


def _pid(item: Dict) -> str:
    return (item.get("doi") or item.get("item_id") or "").lower()


def creators(authors: str) -> List[Dict]:
    """'Dietvorst, B. J.; Simmons, J. P.' or 'Berkeley J. Dietvorst; Joseph P. Simmons' -> Zotero creators."""
    out = []
    for a in (authors or "").replace(" et al.", "").split(";"):
        a = a.strip()
        if not a:
            continue
        if "," in a:
            last, first = [p.strip() for p in a.split(",", 1)]
        else:
            parts = a.split()
            last, first = parts[-1], " ".join(parts[:-1])
        out.append({"creatorType": "author", "firstName": first, "lastName": last} if first
                   else {"creatorType": "author", "name": last})
    return out


def note_html(item: Dict, fields: List[Dict], labels: Optional[Dict] = None) -> str:
    """The child note: why the paper was kept, the reader's RQ / motivation with their PDF pages."""
    lab = labels or {}
    e = html.escape
    parts = [f"<h2>{e(lab.get('title', 'Research EZ notes'))}</h2>"]
    if item.get("curiosity"):
        parts.append(f"<p><b>{e(lab.get('curiosity', 'Why I picked it'))}:</b> {e(item['curiosity'])}</p>")
    for f in fields:
        if f["field"] not in ("rq", "motivation", "limitation", "future"):
            continue
        page = f.get("verified_page") or f.get("page")
        quote = f" <i>“{e(f['quote'])}”</i>" if f.get("quote") else ""
        parts.append(f"<p><b>{e(lab.get(f['field'], f['field']))}</b> (p.{page or '?'}): {e(f.get('text') or '')}"
                     f"{quote}</p>")
    if item.get("note"):
        parts.append(f"<p>{e(item['note'])}</p>")
    return "".join(parts)


def objects(items: List[Dict], labels: Optional[Dict] = None) -> List[Dict]:
    """Parent journalArticle objects, each followed by its child note."""
    by_item: Dict[str, List[Dict]] = {}
    for f in store.reader_fields():
        by_item.setdefault(f["item_id"], []).append(f)
    out = []
    for it in items:
        key = local_key()
        parent = {"key": key, "itemType": "journalArticle", "title": it.get("title") or "",
                  "creators": creators(it.get("authors") or it.get("first_author") or ""),
                  "date": str(it.get("year") or ""), "publicationTitle": it.get("journal") or "",
                  "volume": it.get("volume") or "", "issue": it.get("issue") or "", "pages": it.get("pages") or "",
                  "DOI": it.get("doi") or "", "abstractNote": it.get("abstract") or "",
                  "url": f"https://doi.org/{it['doi']}" if it.get("doi") else "",
                  "tags": [{"tag": "Research EZ"}] + ([{"tag": "Key paper"}] if it.get("starred") else []),
                  "collections": [], "relations": {}}
        out.append(parent)
        out.append({"itemType": "note", "parentItem": key, "note": note_html(it, by_item.get(it["item_id"], []), labels),
                    "tags": [], "collections": [], "relations": {}})
    return out


def to_push(only_new: bool = True) -> List[Dict]:
    done = pushed_ids() if only_new else set()
    return [i for i in store.list_shortlist() if _pid(i) and _pid(i) not in done]


def _post(session, user_id: str, api_key: str, batch: List[Dict], tries: int = 3) -> Dict:
    for attempt in range(1, tries + 1):
        try:
            r = session.post(f"{API}/users/{user_id}/items", data=json.dumps(batch), timeout=30,
                             headers={"Zotero-API-Key": api_key, "Zotero-API-Version": "3",
                                      "Content-Type": "application/json",
                                      "Zotero-Write-Token": secrets.token_hex(16)})
        except requests.RequestException:
            if attempt == tries:
                raise ZoteroPushError("zp_network")
            time.sleep(2 * attempt)
            continue
        if r.status_code in (429, 503):
            if attempt == tries:
                raise ZoteroPushError("zp_rate_limited", r.status_code)
            time.sleep(min(60.0, float(r.headers.get("Retry-After") or 5 * attempt)))
            continue
        if r.status_code == 403:
            raise ZoteroPushError("zp_forbidden", 403)
        if r.status_code != 200:
            raise ZoteroPushError("zp_http", r.status_code)
        backoff = r.headers.get("Backoff")
        if backoff:
            time.sleep(min(60.0, float(backoff)))
        return r.json() or {}
    raise ZoteroPushError("zp_http")


def push(user_id: str, api_key: str, items: Optional[List[Dict]] = None, labels: Optional[Dict] = None,
         session=None, on_status: StatusFn = None) -> Dict[str, int]:
    """Send the papers (default: shortlist papers not sent before). Returns {sent, failed}."""
    if not (user_id or "").strip().isdigit():
        raise ZoteroPushError("zp_no_user")
    items = to_push() if items is None else items
    session = session or requests.Session()
    sent, failed = 0, 0
    per_batch = BATCH // 2          # a paper is two objects: the item and its note
    for i in range(0, len(items), per_batch):
        chunk = items[i:i + per_batch]
        answer = _post(session, user_id.strip(), api_key.strip(), objects(chunk, labels))
        ok_index = {int(k) for k in (answer.get("successful") or {})} | {int(k) for k in (answer.get("unchanged") or {})}
        done = [it for j, it in enumerate(chunk) if 2 * j in ok_index]     # the parent's index
        _mark_pushed([_pid(it) for it in done])
        sent += len(done)
        failed += len(chunk) - len(done)
        _emit(on_status, "zp_batch", sent=sent, total=len(items))
    return {"sent": sent, "failed": failed}
