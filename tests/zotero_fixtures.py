"""Fake Zotero for the Zotero import tests: one description of a library is served two ways,
  * MockZoteroServer: a local HTTP server on 127.0.0.1 that answers like the Zotero local API
    (/api/users/0/...) and Better BibTeX JSON-RPC (/better-bibtex/json-rpc)
  * build_sqlite(): a small zotero.sqlite (+ better-bibtex.sqlite + storage/ files) with the same data,
    using the Zotero tables that core/zotero_snapshot.py reads.
The library is a plain dict, so a test can change it (add / remove items, swap a PDF) and sync again.
The fixtures are generated in a temporary folder at test time (no binary files in the repository).
"""

import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    import pymupdf as fitz
except ImportError:
    import fitz


def make_pdf(path: Path, text: str, pages: int = 2) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"{text} - page {i + 1}")
    doc.save(str(path))
    doc.close()
    return path


class Library:
    """collections: {key: {"name", "parent"}}
    items: {key: {"type", "title", "creators", "date", "DOI", "extra", "citekey", "collections",
                  "version", "trashed", "attachments": [{"key", "path" | None, "filename", "title",
                  "tags", "storage" (bool), "rel" (linked relative path), "contentType"}]}}"""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.data_dir = self.root / "Zotero"
        self.linked_base = self.root / "Linked Papers"
        self.collections = {}
        self.items = {}
        self.version = 1

    # -------------------------------------------------------------- building
    def collection(self, key, name, parent=None):
        self.collections[key] = {"name": name, "parent": parent}

    def item(self, key, title, author="Smith", year=2020, doi="", collections=("COLA",), citekey="",
             item_type="journalArticle", extra="", journal="Journal of Tests", pdfs=None):
        """pdfs: list of (filename, text, kind) with kind storage | linked:<relative path> | missing."""
        self.version += 1
        it = {"type": item_type, "title": title, "date": str(year),
              "creators": [{"creatorType": "author", "firstName": "Anna", "lastName": author}],
              "DOI": doi, "extra": extra, "citekey": citekey, "collections": list(collections),
              "version": self.version, "trashed": False, "journal": journal, "attachments": []}
        self.items[key] = it
        for n, (filename, text, kind) in enumerate(pdfs or [], start=1):
            self.attach(key, f"{key}P{n}", filename, text, kind)
        return it

    def attach(self, item_key, att_key, filename, text, kind="storage", tags=(), title=""):
        att = {"key": att_key, "filename": filename, "title": title or filename, "tags": list(tags),
               "contentType": "application/pdf", "storage": False, "rel": None, "path": None}
        if kind == "storage":
            att["storage"] = True
            att["path"] = str(make_pdf(self.data_dir / "storage" / att_key / filename, text))
        elif kind.startswith("linked:"):
            att["rel"] = kind[len("linked:"):]
            att["path"] = str(make_pdf(self.linked_base / att["rel"], text))
        elif kind == "missing":
            att["storage"] = True             # Zotero knows the attachment, the file is not on disk
        self.items[item_key]["attachments"].append(att)
        self.bump(item_key)
        return att

    def bump(self, item_key):
        self.version += 1
        self.items[item_key]["version"] = self.version

    # -------------------------------------------------------------- JSON like the local API
    def item_json(self, key):
        it = self.items[key]
        data = {"key": key, "version": it["version"], "itemType": it["type"], "title": it["title"],
                "creators": it["creators"], "date": it["date"], "DOI": it["DOI"], "extra": it["extra"],
                "publicationTitle": it["journal"], "collections": it["collections"], "tags": []}
        if it["trashed"]:
            data["deleted"] = 1
        return {"key": key, "version": it["version"], "library": {"type": "user", "id": 0}, "data": data}

    def attachment_json(self, parent, att):
        return {"key": att["key"], "version": self.version, "library": {"type": "user", "id": 0},
                "data": {"key": att["key"], "itemType": "attachment", "parentItem": parent,
                         "linkMode": "imported_file" if att["storage"] else "linked_file",
                         "title": att["title"], "filename": att["filename"], "contentType": att["contentType"],
                         "tags": [{"tag": t} for t in att["tags"]]}}

    def find_attachment(self, key):
        for it in self.items.values():
            for a in it["attachments"]:
                if a["key"] == key:
                    return a
        return None


class MockZoteroServer:
    def __init__(self, library: Library, bbt: bool = True, forbidden: bool = False):
        self.library, self.bbt, self.forbidden = library, bbt, forbidden
        self.requests = []
        lib, srv = library, self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body=None, ctype="application/json"):
                raw = b"" if body is None else (body if isinstance(body, bytes) else
                                               (json.dumps(body) if ctype == "application/json" else body).encode())
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Last-Modified-Version", str(lib.version))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                srv.requests.append(("GET", self.path))
                if srv.forbidden:
                    return self._send(403, "Local API is not enabled", "text/plain")
                u = urlparse(self.path)
                q = parse_qs(u.query)
                parts = u.path.strip("/").split("/")
                if parts[:3] != ["api", "users", "0"]:
                    return self._send(404, "No endpoint found", "text/plain")
                rest = parts[3:]
                if rest == ["collections"]:
                    out = [{"key": k, "version": 1, "library": {"type": "user", "id": 0},
                            "data": {"key": k, "name": c["name"], "parentCollection": c["parent"] or False}}
                           for k, c in lib.collections.items()]
                    return self._send(200, self._page(out, q))
                if len(rest) == 4 and rest[0] == "collections" and rest[2:] == ["items", "top"]:
                    out = [lib.item_json(k) for k, it in lib.items.items()
                           if rest[1] in it["collections"] and not it["trashed"]]
                    return self._send(200, self._page(out, q))
                if len(rest) == 3 and rest[0] == "items" and rest[2] == "children":
                    it = lib.items.get(rest[1])
                    if not it:
                        return self._send(404, "Not found", "text/plain")
                    return self._send(200, self._page([lib.attachment_json(rest[1], a) for a in it["attachments"]], q))
                if len(rest) == 5 and rest[0] == "items" and rest[2:] == ["file", "view", "url"]:
                    a = lib.find_attachment(rest[1])
                    if not a or not a["path"]:
                        return self._send(404, "Not found", "text/plain")
                    return self._send(200, Path(a["path"]).as_uri(), "text/plain")
                if len(rest) == 2 and rest[0] == "items":
                    if rest[1] not in lib.items:
                        return self._send(404, "Not found", "text/plain")
                    return self._send(200, lib.item_json(rest[1]))
                return self._send(404, "No endpoint found", "text/plain")

            def _page(self, rows, q):
                start = int(q.get("start", ["0"])[0])
                limit = int(q.get("limit", [str(len(rows) or 1)])[0])
                return rows[start:start + limit]

            def do_POST(self):
                srv.requests.append(("POST", self.path))
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if self.path != "/better-bibtex/json-rpc" or not srv.bbt:
                    return self._send(404, "No endpoint found", "text/plain")
                if body.get("method") == "api.ready":
                    return self._send(200, {"jsonrpc": "2.0", "id": body.get("id"),
                                            "result": {"betterbibtex": "7.0.0", "zotero": "7.0.0"}})
                if body.get("method") == "item.citationkey":
                    keys = body["params"][0]
                    res = {k: lib.items[k.split(":")[-1]]["citekey"] for k in keys
                           if k.split(":")[-1] in lib.items and lib.items[k.split(":")[-1]]["citekey"]}
                    return self._send(200, {"jsonrpc": "2.0", "id": body.get("id"), "result": res})
                return self._send(200, {"jsonrpc": "2.0", "id": body.get("id"),
                                        "error": {"code": -32601, "message": "Method not found"}})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base_url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def free_port_url() -> str:
    """A localhost URL where nothing listens (Zotero closed)."""
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return f"http://127.0.0.1:{port}"


ZOTERO_SCHEMA = """
CREATE TABLE libraries (libraryID INTEGER PRIMARY KEY, type TEXT NOT NULL);
CREATE TABLE itemTypes (itemTypeID INTEGER PRIMARY KEY, typeName TEXT);
CREATE TABLE fields (fieldID INTEGER PRIMARY KEY, fieldName TEXT);
CREATE TABLE items (itemID INTEGER PRIMARY KEY, itemTypeID INT, libraryID INT, key TEXT, version INT DEFAULT 0);
CREATE TABLE itemDataValues (valueID INTEGER PRIMARY KEY, value UNIQUE);
CREATE TABLE itemData (itemID INT, fieldID INT, valueID INT, PRIMARY KEY (itemID, fieldID));
CREATE TABLE creators (creatorID INTEGER PRIMARY KEY, firstName TEXT, lastName TEXT, fieldMode INT);
CREATE TABLE creatorTypes (creatorTypeID INTEGER PRIMARY KEY, creatorType TEXT);
CREATE TABLE itemCreators (itemID INT, creatorID INT, creatorTypeID INT, orderIndex INT);
CREATE TABLE collections (collectionID INTEGER PRIMARY KEY, collectionName TEXT, parentCollectionID INT,
                          libraryID INT, key TEXT);
CREATE TABLE collectionItems (collectionID INT, itemID INT, orderIndex INT DEFAULT 0);
CREATE TABLE itemAttachments (itemID INTEGER PRIMARY KEY, parentItemID INT, linkMode INT, contentType TEXT,
                              path TEXT);
CREATE TABLE deletedItems (itemID INTEGER PRIMARY KEY);
CREATE TABLE tags (tagID INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE itemTags (itemID INT, tagID INT, type INT DEFAULT 0);
"""


def build_sqlite(lib: Library, wal_extra=None) -> Path:
    """Write lib as zotero.sqlite + better-bibtex.sqlite in lib.data_dir. Returns the zotero.sqlite path.
    wal_extra: (key, title) of one more item written in WAL mode and NOT checkpointed (the
    connection is returned open in lib.wal_conn) to check that the snapshot sees -wal content."""
    lib.data_dir.mkdir(parents=True, exist_ok=True)
    path = lib.data_dir / "zotero.sqlite"
    for p in (path, path.with_name("zotero.sqlite-wal"), path.with_name("zotero.sqlite-shm")):
        if p.exists():
            p.unlink()
    conn = sqlite3.connect(path)
    conn.executescript(ZOTERO_SCHEMA)
    conn.execute("INSERT INTO libraries VALUES (1, 'user')")
    types, fields, values = {}, {}, {}

    def tid(name):
        if name not in types:
            types[name] = len(types) + 1
            conn.execute("INSERT INTO itemTypes VALUES (?, ?)", (types[name], name))
        return types[name]

    def setf(item_id, name, value):
        if not value:
            return
        if name not in fields:
            fields[name] = len(fields) + 1
            conn.execute("INSERT INTO fields VALUES (?, ?)", (fields[name], name))
        if value not in values:
            values[value] = len(values) + 1
            conn.execute("INSERT INTO itemDataValues VALUES (?, ?)", (values[value], value))
        conn.execute("INSERT INTO itemData VALUES (?, ?, ?)", (item_id, fields[name], values[value]))

    conn.execute("INSERT INTO creatorTypes VALUES (1, 'author')")
    coll_ids = {k: n for n, k in enumerate(lib.collections, start=1)}
    for k, c in lib.collections.items():
        conn.execute("INSERT INTO collections VALUES (?, ?, ?, 1, ?)",
                     (coll_ids[k], c["name"], coll_ids.get(c["parent"]), k))
    next_id = [1]

    def new_item(type_name, key, version):
        i = next_id[0]
        next_id[0] += 1
        conn.execute("INSERT INTO items VALUES (?, ?, 1, ?, ?)", (i, tid(type_name), key, version))
        return i

    tag_ids = {}
    for key, it in lib.items.items():
        iid = new_item(it["type"], key, it["version"])
        setf(iid, "title", it["title"])
        setf(iid, "date", it["date"])
        setf(iid, "DOI", it["DOI"])
        setf(iid, "extra", it["extra"])
        setf(iid, "publicationTitle", it["journal"])
        for n, cr in enumerate(it["creators"]):
            cur = conn.execute("INSERT INTO creators (firstName, lastName, fieldMode) VALUES (?, ?, 0)",
                               (cr.get("firstName", ""), cr.get("lastName", "")))
            conn.execute("INSERT INTO itemCreators VALUES (?, ?, 1, ?)", (iid, cur.lastrowid, n))
        for ck in it["collections"]:
            conn.execute("INSERT INTO collectionItems VALUES (?, ?, 0)", (coll_ids[ck], iid))
        if it["trashed"]:
            conn.execute("INSERT INTO deletedItems VALUES (?)", (iid,))
        for a in it["attachments"]:
            aid = new_item("attachment", a["key"], it["version"])
            setf(aid, "title", a["title"])
            if a["storage"]:
                raw, mode = f"storage:{a['filename']}", 0
            else:
                raw, mode = f"attachments:{a['rel']}", 2
            conn.execute("INSERT INTO itemAttachments VALUES (?, ?, ?, ?, ?)", (aid, iid, mode, a["contentType"], raw))
            for t in a["tags"]:
                if t not in tag_ids:
                    tag_ids[t] = len(tag_ids) + 1
                    conn.execute("INSERT INTO tags VALUES (?, ?)", (tag_ids[t], t))
                conn.execute("INSERT INTO itemTags VALUES (?, ?, 0)", (aid, tag_ids[t]))
    conn.commit()
    conn.close()
    bbt = sqlite3.connect(lib.data_dir / "better-bibtex.sqlite")
    bbt.execute("DROP TABLE IF EXISTS citationkey")
    bbt.execute("CREATE TABLE citationkey (itemID INT, itemKey TEXT, libraryID INT, citationKey TEXT, pinned INT)")
    for n, (key, it) in enumerate(lib.items.items(), start=1):
        if it["citekey"]:
            bbt.execute("INSERT INTO citationkey VALUES (?, ?, 1, ?, 0)", (n, key, it["citekey"]))
    bbt.commit()
    bbt.close()
    if wal_extra:
        wconn = sqlite3.connect(path)
        wconn.execute("PRAGMA journal_mode = WAL")
        wconn.execute("PRAGMA wal_autocheckpoint = 0")
        key, title = wal_extra
        cur = wconn.execute("INSERT INTO items (itemTypeID, libraryID, key, version) VALUES (?, 1, ?, 99)",
                            (types["journalArticle"], key))
        iid = cur.lastrowid
        vid = wconn.execute("INSERT INTO itemDataValues (value) VALUES (?)", (title,)).lastrowid
        wconn.execute("INSERT INTO itemData VALUES (?, ?, ?)", (iid, fields["title"], vid))
        wconn.execute("INSERT INTO collectionItems VALUES (1, ?, 0)", (iid,))
        wconn.commit()
        lib.wal_conn = wconn
    return path
