"""Orphan data of the normalization step, and what deleting a paper takes with it.

Variables are not stored per paper: a row of `variables` is one (raw name, measure) pair, used by
the relationships of one or more papers. So after a paper is deleted, the variables that only that
paper used stay behind ("orphans"), with their constructs and families. This module finds them:

- orphan variable  : its var_key is not produced by any relationship left in the database
                     (approved or not; core.normalize.collect_variables decides the var_keys);
- orphan construct : no variable (any status) points at it any more;
- orphan family    : no construct (any status) points at it any more.

purge_orphans() deletes them in one transaction, after a backup copy of the database
(data/backups/<db name>_<time>.db, git-ignored like every *.db). delete_preview(citekey) gives
the numbers the confirm dialog shows before a paper is deleted.
"""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Dict, List, Optional

import core.db as db
from core.normalize import collect_variables

BACKUP_DIR = Path("data/backups")


def _rows(conn, sql, args=()):
    conn.row_factory = sqlite3.Row
    return [dict(r) for r in conn.execute(sql, args)]


def find_orphans(exclude_citekey: Optional[str] = None) -> Dict[str, List[str]]:
    """{"variables": [var_key], "constructs": [name], "families": [name]} that would be orphans
    (now, or after the relationships of `exclude_citekey` are gone)."""
    conn = db.get_connection()
    try:
        rels = _rows(conn, "SELECT * FROM relationships WHERE citekey != ?", (exclude_citekey or "",))
        variables = _rows(conn, "SELECT var_key, construct FROM variables")
        constructs = _rows(conn, "SELECT name, family FROM constructs")
        families = [r[0] for r in conn.execute("SELECT name FROM families")]
    finally:
        conn.close()
    used = {v["var_key"] for v in collect_variables(rels)}
    orphan_vars = [v["var_key"] for v in variables if v["var_key"] not in used]
    left_constructs = {(v["construct"] or "").strip().lower() for v in variables if v["var_key"] in used}
    orphan_cons = [c["name"] for c in constructs if c["name"].strip().lower() not in left_constructs]
    gone = {n.lower() for n in orphan_cons}
    left_families = {(c["family"] or "").strip().lower() for c in constructs if c["name"].lower() not in gone}
    orphan_fams = [f for f in families if f.strip().lower() not in left_families]
    return {"variables": orphan_vars, "constructs": orphan_cons, "families": orphan_fams}


def counts(orphans: Dict[str, List[str]]) -> Dict[str, int]:
    return {k: len(v) for k, v in orphans.items()}


def backup_db(tag: str = "backup") -> Optional[str]:
    """Copy the database (SQLite backup API, safe while the app has it open). Returns the path."""
    src = Path(db.DB_PATH)
    if not src.exists():
        return None
    folder = src.resolve().parent / BACKUP_DIR if not BACKUP_DIR.is_absolute() else BACKUP_DIR
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{src.stem}_{tag}_{time.strftime('%Y%m%d_%H%M%S')}.db"
    with sqlite3.connect(str(src)) as s, sqlite3.connect(str(dest)) as d:
        s.backup(d)
    return str(dest)


def purge_orphans(backup: bool = True) -> Dict:
    """Delete orphan variables, constructs and families. Returns the counts and the backup path."""
    orphans = find_orphans()
    result = {**counts(orphans), "backup": None}
    if not any(orphans.values()):
        return result
    if backup:
        result["backup"] = backup_db("before_cleanup")
    conn = db.get_connection()
    try:
        with conn:
            conn.executemany("DELETE FROM variables WHERE var_key = ?", [(k,) for k in orphans["variables"]])
            conn.executemany("DELETE FROM constructs WHERE name = ? COLLATE NOCASE",
                             [(n,) for n in orphans["constructs"]])
            conn.executemany("UPDATE constructs SET merge_into = NULL WHERE merge_into = ? COLLATE NOCASE",
                             [(n,) for n in orphans["constructs"]])
            conn.executemany("DELETE FROM families WHERE name = ? COLLATE NOCASE", [(n,) for n in orphans["families"]])
    finally:
        conn.close()
    return result


def delete_preview(citekey: str) -> Dict[str, int]:
    """What deleting one paper removes: pages, relationships, approved, and the variables /
    constructs / families that only this paper used."""
    return {**db.paper_counts(citekey), **counts(find_orphans(exclude_citekey=citekey))}
