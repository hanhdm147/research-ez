"""Bounded, cached metadata lookups for Scout papers missing an abstract."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from html.parser import HTMLParser
from ipaddress import ip_address
import json
import re
import socket
import sqlite3
from threading import Lock
from time import monotonic
from urllib.parse import quote, urljoin, urlsplit

import requests

from core import db, openalex, scout_search
from core.scout_trends import TAVILY_URL

_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="scout-abstract")
_LOCK = Lock()
_PENDING = {}


def _json(url, timeout, **kwargs):
    try:
        response = requests.get(url, timeout=timeout, **kwargs)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError):
        return {}


class _AbstractMeta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = {}

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            attrs = dict(attrs)
            name = (attrs.get("name") or attrs.get("property") or "").lower()
            if name in ("citation_abstract", "og:description") and attrs.get("content"):
                self.values.setdefault(name, attrs["content"])


def _public_https(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return False
    try:
        if parsed.port not in (None, 443):
            return False
        addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
        return bool(addresses) and all(ip_address(addr[4][0]).is_global for addr in addresses)
    except (OSError, ValueError):
        return False


def _publisher(doi, deadline):
    url = "https://doi.org/" + quote(doi, safe="/")
    parser = _AbstractMeta()
    try:
        for _ in range(5):
            left = deadline - monotonic()
            if left <= 0 or not _public_https(url):
                return "", ""
            with requests.get(url, timeout=min(left, 3), stream=True, allow_redirects=False) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["Location"])
                    continue
                response.raise_for_status()
                size = 0
                for chunk in response.iter_content(8192):
                    parser.feed(chunk.decode(response.encoding or "utf-8", errors="replace"))
                    size += len(chunk)
                    if parser.values.get("citation_abstract") or size >= 131072 or monotonic() >= deadline:
                        break
                return parser.values.get("citation_abstract", ""), parser.values.get("og:description", "")
    except (requests.RequestException, ValueError, LookupError):
        pass
    return "", ""


def _tavily(doi, title, api_key, timeout):
    query = " ".join(f'"{term}"' for term in (doi, title[:160]) if term)
    try:
        response = requests.post(
            TAVILY_URL, json={"query": f"{query} abstract",
                              "max_results": 3, "search_depth": "basic"},
            headers={"Authorization": f"Bearer {api_key}"}, timeout=timeout)
        response.raise_for_status()
        for result in response.json().get("results") or []:
            # A search excerpt needs a visible link to this specific paper.
            text = str(result.get("content") or "").strip()
            source = str(result.get("url") or "").casefold()
            headline = str(result.get("title") or "").casefold()
            same_doi = doi and (doi in source or doi in text.casefold())
            same_title = title and title.casefold() in headline
            if text and (same_doi or same_title):
                return text[:1500]
    except (requests.RequestException, ValueError):
        pass
    return ""


def _lookup(doi, title, tavily_key, crossref_fetch):
    result = {}
    if not doi:
        return result
    deadline = monotonic() + 12
    abstract = crossref_fetch(doi) if crossref_fetch else scout_search.crossref_abstract(doi, timeout=2)
    if abstract:
        return {"abstract": abstract, "abstract_source": "crossref"}
    paper = _json("https://api.semanticscholar.org/graph/v1/paper/DOI:" + quote(doi, safe="/"),
                  4, params={"fields": "abstract,tldr"}) or {}
    if text := (paper.get("tldr") or {}).get("text"):
        result["s2_tldr"] = text
    if abstract := paper.get("abstract"):
        return dict(result, abstract=abstract, abstract_source="semantic_scholar")
    pmc = _json("https://www.ebi.ac.uk/EuropePMC/webservices/rest/search", 3,
                params={"query": f'DOI:"{doi}"', "format": "json", "resultType": "core", "pageSize": 1})
    for item in (pmc.get("resultList") or {}).get("result") or []:
        if openalex.normalize_doi(item.get("doi") or "") == doi and item.get("abstractText"):
            return dict(result, abstract=scout_search._strip_jats(item["abstractText"]), abstract_source="europe_pmc")
    abstract, description = _publisher(doi, min(deadline, monotonic() + 3))
    if abstract:
        return dict(result, abstract=abstract, abstract_source="publisher")
    if description and len(description) >= 100:
        result["abstract_excerpt"] = description
    return result


def _ensure_cache(connection):
    connection.execute("""CREATE TABLE IF NOT EXISTS scout_abstract_cache (
        paper_key TEXT PRIMARY KEY, payload TEXT NOT NULL, tavily_checked INTEGER NOT NULL
    )""")



def _cached(path, key, doi, title, tavily_key, crossref_fetch):
    with closing(sqlite3.connect(path, timeout=5)) as connection:
        _ensure_cache(connection)
        saved = connection.execute(
            "SELECT payload, tavily_checked FROM scout_abstract_cache WHERE paper_key=?", (key,)).fetchone()
    result = json.loads(saved[0]) if saved else _lookup(doi, title, tavily_key, crossref_fetch)
    checked = bool(saved and saved[1])
    if tavily_key and (doi or title) and not checked and not result.get("abstract"):
        if excerpt := _tavily(doi, title, tavily_key, 3):
            result["abstract_excerpt"] = excerpt
        checked = True
    if not saved or checked != bool(saved[1]):
        with closing(sqlite3.connect(path, timeout=5)) as connection, connection:
            connection.execute("INSERT OR REPLACE INTO scout_abstract_cache VALUES (?, ?, ?)",
                               (key, json.dumps(result, ensure_ascii=False), int(checked)))
    return result


def cached_for(papers):
    """Read existing previews in one local connection without scheduling network work."""
    keys = {key for paper in papers if not paper.get("abstract") and (key := paper_key(paper))}
    if not keys:
        return {}
    with closing(db.get_connection()) as connection:
        _ensure_cache(connection)
        placeholders = ",".join("?" for _ in keys)
        rows = connection.execute(
            f"SELECT paper_key, payload FROM scout_abstract_cache WHERE paper_key IN ({placeholders})", tuple(keys))
        return {key: json.loads(payload) for key, payload in rows}


def paper_key(paper):
    doi = openalex.normalize_doi(paper.get("doi") or "")
    return doi or paper.get("openalex_id") or paper.get("work_id")


def submit(paper, tavily_key="", crossref_fetch=None):
    """Share in-flight lookups for the same SQLite database and paper."""
    key = paper_key(paper)
    if not key or paper.get("abstract"):
        return None
    lookup = (str(db.DB_PATH), key)
    with _LOCK:
        if lookup in _PENDING:
            return _PENDING[lookup]
        future = _POOL.submit(_cached, lookup[0], key, openalex.normalize_doi(paper.get("doi") or ""),
                              paper.get("title") or "", tavily_key, crossref_fetch)
        _PENDING[lookup] = future

    def forget(_):
        with _LOCK:
            _PENDING.pop(lookup, None)

    future.add_done_callback(forget)
    return future


def enrich(paper, tavily_key="", timeout=8):
    future = submit(paper, tavily_key)
    if future is None:
        return {}
    try:
        return future.result(timeout=timeout)
    except (TimeoutError, sqlite3.Error, requests.RequestException, ValueError):
        return {}
