"""Offline fallback: read a PRIVATE COPY of zotero.sqlite when Zotero is closed. READ ONLY.

Safety rule: the user's Zotero files are never opened by SQLite. They are only read byte by byte
(shutil.copyfile) into a fresh temporary folder:
    zotero.sqlite (+ zotero.sqlite-wal if present) and better-bibtex.sqlite (+ -wal)
and the copy is opened. The copy is opened normally (then PRAGMA query_only = ON) instead of with
"mode=ro&immutable=1": immutable=1 makes SQLite ignore the -wal file, so changes Zotero had not yet
checkpointed would be missed. The temporary folder is deleted afterwards. The tests check that the
SHA-256 and mtime of the original files do not change.

Use this mode only while Zotero is CLOSED: a copy taken while Zotero writes may be inconsistent
(the local API is the right tool when Zotero is open).

Zotero schema used (stable for years, but internal; NOT verified against a real Zotero 7/8 database
in this cloud session): items, itemTypes(Combined), itemData, itemDataValues, fields(Combined),
creators, itemCreators, creatorTypes, collections, collectionItems, itemAttachments, deletedItems,
libraries. Attachment paths: "storage:<file>" -> <data dir>/storage/<attachment key>/<file>;
"attachments:<relative path>" -> <linked attachment base dir>/<relative path> (Zotero setting
"Linked Attachment Base Directory"; must be given once, it lives in Zotero's prefs.js); anything else
is an absolute path. Better BibTeX keys: table citationkey(itemKey, libraryID, citationKey) in
better-bibtex.sqlite; if that table is missing the keys fall back to Extra / app rule.
"""

import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from core.zotero_models import (NEVER_ITEMS, ZoteroAttachment, ZoteroCollection, ZoteroItem,
                                descendants)

LINK_MODES = {0: "imported_file", 1: "imported_url", 2: "linked_file", 3: "linked_url"}
SNAPSHOT = "zotero_snapshot"   # connection-state event code


def default_data_dir() -> str:
    """Zotero's default data directory: %USERPROFILE%\\Zotero (Windows) / ~/Zotero."""
    return str(Path.home() / "Zotero")


def _copy_db(src: Path, dst_dir: Path) -> Optional[Path]:
    if not src.is_file():
        return None
    dst = dst_dir / src.name
    shutil.copyfile(src, dst)              # reads the source, never opens it with SQLite
    wal = src.with_name(src.name + "-wal")
    if wal.is_file():
        shutil.copyfile(wal, dst_dir / wal.name)
    return dst


class ZoteroSnapshot:
    """with ZoteroSnapshot(data_dir) as snap: snap.list_collections() ..."""

    def __init__(self, data_dir: Optional[str] = None, linked_base_dir: Optional[str] = None):
        self.data_dir = Path(data_dir or default_data_dir())
        self.linked_base_dir = linked_base_dir
        self.has_bbt = False
        self.library_version = None
        self._tmp: Optional[str] = None
        self.conn: Optional[sqlite3.Connection] = None
        self.bbt: Dict[str, str] = {}
        self.bbt_pinned: Dict[str, Optional[bool]] = {}

    # ---------------------------------------------------------------- lifecycle
    def __enter__(self):
        src = self.data_dir / "zotero.sqlite"
        if not src.is_file():
            raise FileNotFoundError(f"zotero.sqlite not found in {self.data_dir}")
        self._tmp = tempfile.mkdtemp(prefix="rez_zotero_")
        copy = _copy_db(src, Path(self._tmp))
        self.conn = sqlite3.connect(str(copy))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA query_only = ON")
        self._lib = self._user_library()
        self._load_bbt()
        return self

    def __exit__(self, *exc):
        if self.conn:
            self.conn.close()
            self.conn = None
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = None

    def _load_bbt(self) -> None:
        copy = _copy_db(self.data_dir / "better-bibtex.sqlite", Path(self._tmp))
        if not copy:
            return
        conn = sqlite3.connect(str(copy))
        try:
            try:
                rows = conn.execute("SELECT itemKey, citationKey, pinned FROM citationkey WHERE libraryID = ?",
                                    (self._lib,)).fetchall()
            except sqlite3.OperationalError:     # older/newer layout without 'pinned'
                rows = [(k, v, None) for k, v in conn.execute(
                    "SELECT itemKey, citationKey FROM citationkey WHERE libraryID = ?", (self._lib,))]
            self.bbt = {k: v for k, v, _ in rows if v}
            self.bbt_pinned = {k: (None if p is None else bool(p)) for k, _, p in rows}
            self.has_bbt = True
        except sqlite3.Error:
            self.bbt = {}
        finally:
            conn.close()

    # ---------------------------------------------------------------- helpers
    def _table(self, *names: str) -> str:
        have = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
        for n in names:
            if n in have:
                return n
        raise sqlite3.OperationalError(f"none of {names} in zotero.sqlite")

    def _user_library(self) -> int:
        try:
            row = self.conn.execute("SELECT libraryID FROM libraries WHERE type = 'user'").fetchone()
            return row[0] if row else 1
        except sqlite3.Error:
            return 1

    # ---------------------------------------------------------------- reads
    def list_collections(self) -> List[ZoteroCollection]:
        rows = self.conn.execute(
            """SELECT c.key, c.collectionName, p.key AS parent_key, c.libraryID FROM collections c
               LEFT JOIN collections p ON p.collectionID = c.parentCollectionID
               WHERE c.libraryID = ?""", (self._lib,)).fetchall()
        return [ZoteroCollection(r["key"], r["collectionName"], r["parent_key"], r["libraryID"]) for r in rows]

    def collection_items(self, collection_key: str, include_subcollections: bool = True
                         ) -> Tuple[List[ZoteroItem], List[str]]:
        keys = [collection_key]
        if include_subcollections:
            keys = descendants(self.list_collections(), collection_key)
        types = self._table("itemTypesCombined", "itemTypes")
        marks = ",".join("?" for _ in keys)
        rows = self.conn.execute(
            f"""SELECT DISTINCT i.itemID, i.key, i.version, i.libraryID, t.typeName
                FROM collectionItems ci
                JOIN collections c ON c.collectionID = ci.collectionID
                JOIN items i ON i.itemID = ci.itemID
                JOIN {types} t ON t.itemTypeID = i.itemTypeID
                WHERE c.key IN ({marks}) AND c.libraryID = ?
                  AND i.itemID NOT IN (SELECT itemID FROM deletedItems)""", (*keys, self._lib)).fetchall()
        items, skipped = [], []
        for r in rows:
            item = ZoteroItem(key=r["key"], item_type=r["typeName"], version=r["version"] or 0,
                              library_id=r["libraryID"])
            if item.item_type in NEVER_ITEMS or not item.is_academic:
                skipped.append(item.key)
                continue
            f = self._fields(r["itemID"])
            item.title, item.date, item.extra = f.get("title", ""), f.get("date", ""), f.get("extra", "")
            item.doi = f.get("DOI", "")
            item.journal = (f.get("publicationTitle") or f.get("proceedingsTitle") or f.get("bookTitle")
                            or f.get("institution") or f.get("university") or f.get("publisher") or "")
            item.citekey_field = f.get("citationKey", "")
            item.citekey_bbt = self.bbt.get(item.key, "")
            item.bbt_pinned = self.bbt_pinned.get(item.key)
            item.creators = self._creators(r["itemID"])
            item.attachments = self._attachments(r["itemID"])
            items.append(item)
        return items, skipped

    def _fields(self, item_id: int) -> Dict[str, str]:
        fields = self._table("fieldsCombined", "fields")
        rows = self.conn.execute(
            f"""SELECT f.fieldName, v.value FROM itemData d
                JOIN {fields} f ON f.fieldID = d.fieldID
                JOIN itemDataValues v ON v.valueID = d.valueID WHERE d.itemID = ?""", (item_id,)).fetchall()
        return {r[0]: r[1] for r in rows}

    def _creators(self, item_id: int) -> List[dict]:
        rows = self.conn.execute(
            """SELECT c.firstName, c.lastName, c.fieldMode, t.creatorType FROM itemCreators ic
               JOIN creators c ON c.creatorID = ic.creatorID
               LEFT JOIN creatorTypes t ON t.creatorTypeID = ic.creatorTypeID
               WHERE ic.itemID = ? ORDER BY ic.orderIndex""", (item_id,)).fetchall()
        out = []
        for r in rows:
            ctype = r["creatorType"] or "author"
            if r["fieldMode"] == 1:          # single-field name (organisations)
                out.append({"creatorType": ctype, "name": r["lastName"] or ""})
            else:
                out.append({"creatorType": ctype, "firstName": r["firstName"] or "", "lastName": r["lastName"] or ""})
        return out

    def _tags(self, item_id: int) -> List[str]:
        try:
            return [r[0] for r in self.conn.execute(
                "SELECT t.name FROM itemTags it JOIN tags t ON t.tagID = it.tagID WHERE it.itemID = ?", (item_id,))]
        except sqlite3.Error:
            return []

    def item_state(self, item_key: str) -> str:
        """'present' / 'trashed' (in Zotero's trash) / 'gone'."""
        row = self.conn.execute("SELECT itemID FROM items WHERE key = ? AND libraryID = ?",
                                (item_key, self._lib)).fetchone()
        if not row:
            return "gone"
        trashed = self.conn.execute("SELECT 1 FROM deletedItems WHERE itemID = ?", (row[0],)).fetchone()
        return "trashed" if trashed else "present"

    def _attachments(self, item_id: int) -> List[ZoteroAttachment]:
        rows = self.conn.execute(
            """SELECT i.itemID, i.key, a.linkMode, a.contentType, a.path FROM itemAttachments a
               JOIN items i ON i.itemID = a.itemID
               WHERE a.parentItemID = ? AND a.itemID NOT IN (SELECT itemID FROM deletedItems)
               ORDER BY i.itemID""", (item_id,)).fetchall()
        out = []
        for r in rows:
            mode = LINK_MODES.get(r["linkMode"], str(r["linkMode"]))
            if mode == "linked_url":
                continue
            att = ZoteroAttachment(key=r["key"], content_type=r["contentType"] or "", link_mode=mode,
                                   title=self._fields(r["itemID"]).get("title", ""), tags=self._tags(r["itemID"]))
            raw = r["path"] or ""
            if raw.startswith("storage:"):
                att.filename = raw[len("storage:"):]
                att.path = str(self.data_dir / "storage" / r["key"] / att.filename)
            elif raw.startswith("attachments:"):
                rel = raw[len("attachments:"):]
                att.filename = rel.replace("\\", "/").rsplit("/", 1)[-1]
                if self.linked_base_dir:
                    att.path = os.path.join(self.linked_base_dir, *rel.replace("\\", "/").split("/"))
                else:
                    att.problem = "LINKED_BASE_DIR_MISSING"
            elif raw:
                att.path = raw
                att.filename = raw.replace("\\", "/").rsplit("/", 1)[-1]
            if att.path and not os.path.isfile(att.path):
                att.problem = "FILE_MISSING_ON_DISK"
                att.path = None
            out.append(att)
        return out
