"""Side database of the Normalize screen: pairs of constructs the user decided to keep apart.

Kept in its own file next to the research database (<db name>_norm.db, git-ignored like every
*.db), like the other new stores (agent checkpoints, effects, queue), so the schema of
research_gap.db does not change. A pair is stored once, in alphabetical order, case-insensitive.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Set, Tuple

import core.db as db


def store_path() -> str:
    p = Path(db.DB_PATH).resolve()
    return str(p.with_name(p.stem + "_norm.db"))


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(store_path(), timeout=5)
    conn.execute("""CREATE TABLE IF NOT EXISTS distinct_pairs (
                        a TEXT NOT NULL, b TEXT NOT NULL,
                        decided_at TEXT DEFAULT (datetime('now', 'localtime')),
                        PRIMARY KEY (a, b))""")
    return conn


def pair_key(x: str, y: str) -> Tuple[str, str]:
    a, b = sorted(((x or "").strip().lower(), (y or "").strip().lower()))
    return a, b


def keep_apart(x: str, y: str) -> None:
    """Remember that x and y are different constructs: the pair is not proposed again."""
    with closing(_connect()) as conn, conn:
        conn.execute("INSERT OR IGNORE INTO distinct_pairs (a, b) VALUES (?, ?)", pair_key(x, y))


def forget_pair(x: str, y: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM distinct_pairs WHERE a = ? AND b = ?", pair_key(x, y))


def distinct_pairs() -> Set[Tuple[str, str]]:
    if not Path(store_path()).exists():
        return set()
    with closing(_connect()) as conn:
        return {(a, b) for a, b in conn.execute("SELECT a, b FROM distinct_pairs")}
