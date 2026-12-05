# core/db.py
"""SQLite setup for Research EZ."""

import json
import sqlite3
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

DB_PATH = "research_gap.db"

# Quote-check columns of the relationships table (step 2). init_db() adds them.
REL_EXTRA_COLUMNS = {
    "verify_status": "TEXT",   # VERIFIED / PAGE_FIXED / UNVERIFIED (NULL = not checked yet)
    "verify_score": "REAL",    # best rapidfuzz similarity, 0-100
    "verified_page": "INTEGER",  # PDF page where the quote was found ('page' keeps the AI's value)
    # prompt v4: study design details (NULL for rows extracted with older prompts)
    "study_id": "TEXT",
    "conditions": "TEXT",
    "sample": "TEXT",
    "effect_size": "TEXT",
    # prompt v5: links and anchors
    "target_hypothesis": "TEXT",  # moderation row: label of the direct hypothesis it moderates
    "table_ref": "TEXT",          # results table and row, e.g. "Table 5: PI x Habit -> BI"
    "quote_type": "TEXT",         # specific / omnibus_summary
    "group_note": "TEXT",         # prompt v5.1: which group shows the stronger effect (categorical moderator)
    "review_source": "TEXT",      # FB-57: who set 'approved': 'auto' (core/flags.py rule) / 'user' / NULL (nobody yet)
}

# Columns added after the first version. init_db() adds them to old databases.
PAPER_EXTRA_COLUMNS = {
    "first_author": "TEXT",
    "year": "INTEGER",
    "title": "TEXT",
    "doi": "TEXT",
    "sha256": "TEXT",       # file fingerprint, to catch the same PDF uploaded twice
    "meta_source": "TEXT",  # crossref / gemini / guess / manual
    "journal": "TEXT",
    "authors": "TEXT",      # all authors, e.g. "Kim, J.; Lee, S."
    "extracted_at": "TEXT", # time of the last successful AI extraction (NULL = not yet)
    "extraction_json": "TEXT",
    "original_path": "TEXT",  # where the uploaded file was found on this computer (may move later)
    # prompt v5 (filled from the extraction by mark_extracted)
    "design": "TEXT",          # SURVEY_SEM / SURVEY_REGRESSION / EXPERIMENT / ... (core/schema.py DESIGNS)
    "theories": "TEXT",        # JSON list of the paper's base theories
    "controls": "TEXT",        # JSON list of control variables
    # prompt v5.1 (FB-10 / FB-21): paper-level TCCM fields and the authors' own gap statements
    "country": "TEXT",
    "sample_n": "INTEGER",
    "data_year": "TEXT",
    "cross_sectional": "INTEGER",  # 1 / 0 / NULL (unknown)
    "outcome_class": "TEXT",       # JSON list: intention / behaviour / wom / purchase / ...
    "author_gaps": "TEXT",         # JSON list of {kind, quote, page, constructs, theme}
    "prompt_version": "TEXT",      # prompt version of the saved extraction
    # FB-53: the user's support label (good / partial / none) when it differs from the automatic one
    "support_override": "TEXT",
    # prompt v5.2 (FB-55, redesign step 5): study-table fields written by the extraction
    "research_focus": "TEXT",      # what the paper studies, at most 35 words (descriptive, no appraisal)
    "sample_profile": "TEXT",      # who the respondents are and how they were recruited
    "setting": "TEXT",             # industry / platform / service setting of the data
    "focal_dvs": "TEXT",           # JSON list: the final dependent variable(s) of the paper's model
    # FB-55 / FB-56: the user's theme tag of the paper (editable; AI theme clustering is step 9)
    "theme": "TEXT",
    # FB-56 (redesign step 9a): 'ai' while the theme is an AI draft tag, 'user' once the user set it
    "theme_source": "TEXT",
    # redesign step 9b: the user's answer to the page-1 design pre-check (good / partial / none)
    "precheck_override": "TEXT",
}


# Columns added to the constructs table by step 3c (construct families).
CONSTRUCT_EXTRA_COLUMNS = {
    "family": "TEXT",
    "family_polarity": "INTEGER NOT NULL DEFAULT 1",
    "family_status": "TEXT",          # None / 'suggested' / 'confirmed'
    "family_source": "TEXT",          # 'ai' / 'user'
    "merge_into": "TEXT",             # suggested synonym (another construct), until confirmed
}


def get_connection() -> sqlite3.Connection:
    # FB-47: background AI jobs write while the page reads. busy_timeout waits up to 5 s for a lock instead
    # of failing at once; WAL lets readers go on while one writer works (the mode is stored in the file, so
    # setting it again is a no-op).
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    conn.execute("PRAGMA busy_timeout = 5000")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.OperationalError:   # another connection holds a lock: keep the current mode
        pass
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Create tables if needed, and add new columns to an old database."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS papers (
            citekey      TEXT PRIMARY KEY,
            pdf_filename TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS pages (
            citekey     TEXT    NOT NULL,
            page_number INTEGER NOT NULL,
            text        TEXT,
            PRIMARY KEY (citekey, page_number),
            FOREIGN KEY (citekey) REFERENCES papers(citekey)
        )
    """)
    existing = {row[1] for row in c.execute("PRAGMA table_info(papers)")}
    for col, col_type in PAPER_EXTRA_COLUMNS.items():
        if col not in existing:
            c.execute(f"ALTER TABLE papers ADD COLUMN {col} {col_type}")
    # One row per tested relationship (the input of the knowledge graph).
    # Raw names and raw measures are kept as extracted; normalization lives in a
    # separate table later, so it can be redone without re-extracting.
    # No ON DELETE CASCADE on purpose: ingest.py uses "INSERT OR REPLACE" on papers,
    # which would silently wipe the relationships of a re-ingested paper.
    c.execute("""
        CREATE TABLE IF NOT EXISTS relationships (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,
            citekey               TEXT    NOT NULL,
            row_no                INTEGER NOT NULL,
            hypothesis_id         TEXT,
            iv                    TEXT,
            iv_measure            TEXT,
            dv                    TEXT,
            dv_measure            TEXT,
            mediator              TEXT,
            moderator             TEXT,
            relation_type         TEXT,
            functional_form       TEXT,
            structural_role       TEXT,
            estimator             TEXT,
            is_main_or_robustness TEXT,
            page                  INTEGER,
            quote                 TEXT,
            source                TEXT    DEFAULT 'app',
            approved              INTEGER NOT NULL DEFAULT 0,
            created_at            TEXT    DEFAULT (datetime('now', 'localtime')),
            UNIQUE (citekey, row_no),
            FOREIGN KEY (citekey) REFERENCES papers(citekey)
        )
    """)
    existing = {row[1] for row in c.execute("PRAGMA table_info(relationships)")}
    for col, col_type in REL_EXTRA_COLUMNS.items():
        if col not in existing:
            c.execute(f"ALTER TABLE relationships ADD COLUMN {col} {col_type}")
    # Step 3 (normalization v2): the shared dictionary of constructs, and one row per
    # (raw variable name, measure) pair telling which construct it belongs to.
    # Different measures stay different rows ("jingle"), even if they share a construct.
    c.execute("""
        CREATE TABLE IF NOT EXISTS constructs (
            name        TEXT PRIMARY KEY COLLATE NOCASE,
            definition  TEXT,
            created_at  TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    # Step 3c: each construct can belong to a broader FAMILY (higher-order construct), with a
    # polarity to that family (e.g. Picking Time -> Work Efficiency: -1). merge_into holds an AI
    # suggestion "this construct is a synonym of that one" until the user confirms it.
    existing = {row[1] for row in c.execute("PRAGMA table_info(constructs)")}
    for col, col_type in CONSTRUCT_EXTRA_COLUMNS.items():
        if col not in existing:
            c.execute(f"ALTER TABLE constructs ADD COLUMN {col} {col_type}")
    c.execute("""
        CREATE TABLE IF NOT EXISTS families (
            name        TEXT PRIMARY KEY COLLATE NOCASE,
            definition  TEXT,
            created_at  TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS variables (
            var_key        TEXT PRIMARY KEY,
            raw_name       TEXT NOT NULL,
            measure        TEXT,
            construct      TEXT,
            polarity       INTEGER NOT NULL DEFAULT 1,
            status         TEXT NOT NULL DEFAULT 'suggested',
            source         TEXT,
            ai_definition  TEXT,
            updated_at     TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    # Papers found from a seed DOI with OpenAlex (step 1b): the "to read" list.
    c.execute("""
        CREATE TABLE IF NOT EXISTS candidates (
            openalex_id    TEXT PRIMARY KEY,
            doi            TEXT,
            title          TEXT,
            year           INTEGER,
            journal        TEXT,
            cited_by_count INTEGER,
            work_type      TEXT,
            direction      TEXT,
            seed_doi       TEXT,
            score          REAL,
            oa_pdf_url     TEXT,
            oa_url         TEXT,
            note           TEXT,
            added_at       TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    # Gap Cards the reviewer approved or edited (step 6b). gap_id comes from core/gaps.py and is
    # stable between runs, so a gap is stored once. card_json = the full card with its citations.
    c.execute("""
        CREATE TABLE IF NOT EXISTS approved_gaps (
            gap_id            TEXT PRIMARY KEY,
            gap_type          INTEGER NOT NULL,
            x                 TEXT,
            y                 TEXT,
            title             TEXT NOT NULL,
            description       TEXT NOT NULL,
            research_question TEXT NOT NULL,
            novelty_label     TEXT,
            status            TEXT NOT NULL,
            question          TEXT,
            card_json         TEXT NOT NULL,
            created_at        TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    # Research models approved by the reviewer (step 6d). thread_id = the run that made the model,
    # so a repeated click stores it once; one gap can have several models.
    c.execute("""
        CREATE TABLE IF NOT EXISTS research_models (
            thread_id  TEXT PRIMARY KEY,
            gap_id     TEXT NOT NULL,
            model_json TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    # FB-53 / FB-39: audit trail of support-label changes (exported with the decision log)
    c.execute("""
        CREATE TABLE IF NOT EXISTS support_log (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            citekey    TEXT NOT NULL,
            auto_badge TEXT,
            user_badge TEXT,
            note       TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    # FB-12 / FB-58 (redesign step 6): the role the USER chose for a construct; it wins over the
    # automatic role rule of core/roles.py everywhere (study table, TCCM, roles view).
    c.execute("""
        CREATE TABLE IF NOT EXISTS construct_roles (
            name       TEXT PRIMARY KEY COLLATE NOCASE,
            role       TEXT NOT NULL,
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    # FB-56 (redesign step 9a): one line of justification per theme (AI draft or the user's text)
    c.execute("""
        CREATE TABLE IF NOT EXISTS themes (
            name          TEXT PRIMARY KEY COLLATE NOCASE,
            justification TEXT,
            source        TEXT,
            updated_at    TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    # FB-61 (redesign step 9c): the USER's own rationale for a hypothesis of the model studio.
    # key = "kind|x|y|via" (lower case). The app never writes this text itself.
    c.execute("""
        CREATE TABLE IF NOT EXISTS hypothesis_rationales (
            key        TEXT PRIMARY KEY,
            text       TEXT NOT NULL,
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    # Research EZ Scout (12/2026): search runs, shortlist, reader fields, framing cards, journal tiers
    from core import bg_jobs, journal_tiers, scout_store   # late import: these modules import this one
    scout_store.ensure_tables(conn)
    journal_tiers.ensure_tables(conn)
    bg_jobs.ensure_tables(conn)
    conn.commit()
    conn.close()
    sync_relationships_from_extractions()
    verify_pending_quotes()
    backfill_paper_meta()


def existing_citekeys() -> Set[str]:
    conn = get_connection()
    keys = {r[0] for r in conn.execute("SELECT citekey FROM papers")}
    conn.close()
    return keys


def find_by_hash(sha256: str) -> Optional[str]:
    """Return the citekey of an already uploaded identical PDF, if any."""
    conn = get_connection()
    row = conn.execute("SELECT citekey FROM papers WHERE sha256 = ?", (sha256,)).fetchone()
    conn.close()
    return row[0] if row else None


def save_paper_meta(citekey: str, first_author: str, year: Optional[int], title: str,
                    doi: str, sha256: str, meta_source: str,
                    journal: str = "", authors: str = "", original_path: str = "") -> None:
    conn = get_connection()
    conn.execute(
        """UPDATE papers SET first_author=?, year=?, title=?, doi=?, sha256=?, meta_source=?,
                             journal=?, authors=?, original_path=?
           WHERE citekey=?""",
        (first_author, year, title, doi, sha256, meta_source, journal, authors,
         original_path or None, citekey),
    )
    conn.commit()
    conn.close()


def mark_extracted(citekey: str, extraction_json: str, source: str = "app") -> None:
    """Remember that this paper has been analyzed, keep the result, and refresh its
    rows in the relationships table (old rows of this paper are replaced)."""
    data = json.loads(extraction_json)
    relationships = data.get("tested_relationships", [])
    design, theories, controls = paper_meta(data)
    tccm = paper_tccm(data)
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE papers SET extracted_at = datetime('now', 'localtime'), extraction_json = ?, "
            "design = ?, theories = ?, controls = ? WHERE citekey = ?",
            (extraction_json, design, theories, controls, citekey),
        )
        conn.execute(f"UPDATE papers SET {', '.join(f'{k} = ?' for k in tccm)} WHERE citekey = ?",
                     (*tccm.values(), citekey))
        _replace_relationships(conn, citekey, relationships, source)
        conn.commit()  # both changes are saved together, or neither
    finally:
        conn.close()
    verify_pending_quotes(citekey)  # check the quotes of the new rows
    from core.flags import auto_approve  # FB-11: VERIFIED + specific rows count without a click
    auto_approve(citekey)


def paper_meta(extraction: Dict) -> tuple:
    """(design, theories JSON, controls JSON) of one extraction dict; None where it has none."""
    info = extraction.get("paper_info") or {}
    design = (extraction.get("paper_design") or {}).get("primary_design")
    theories = [t for t in info.get("base_theories") or [] if str(t).strip()]
    controls = [c for c in info.get("control_variables") or [] if str(c).strip()]
    return (design, json.dumps(theories, ensure_ascii=False) if theories else None,
            json.dumps(controls, ensure_ascii=False) if controls else None)


def paper_tccm(extraction: Dict) -> Dict:
    """Prompt v5.1 paper-level fields of one extraction dict, ready for the papers columns
    (None where the extraction has none, e.g. older prompts)."""
    info = extraction.get("paper_info") or {}
    cs = info.get("cross_sectional")
    gaps = extraction.get("author_gaps") or []
    oc = info.get("outcome_classes") or []
    return {
        "country": (info.get("country") or None),
        "sample_n": info.get("sample_n") if isinstance(info.get("sample_n"), int) else None,
        "data_year": info.get("data_collection_year") or None,
        "cross_sectional": None if cs is None else int(bool(cs)),
        "outcome_class": json.dumps(oc, ensure_ascii=False) if oc else None,
        "author_gaps": json.dumps(gaps, ensure_ascii=False) if gaps else None,
        "prompt_version": (extraction.get("run_info") or {}).get("prompt_version"),
        # prompt v5.2 (older extractions have none of these: NULL)
        "research_focus": (str(info.get("research_focus") or "").strip() or None),
        "sample_profile": (str(info.get("sample_profile") or "").strip() or None),
        "setting": (str(info.get("setting") or "").strip() or None),
        "focal_dvs": json.dumps(fd, ensure_ascii=False) if (fd := [str(d).strip() for d in
                                                                  info.get("focal_dvs") or [] if str(d).strip()]) else None,
    }


# ------------------------------------------------------------ study table / roles (redesign steps 4 and 6)
def set_paper_theme(citekey: str, theme: Optional[str], source: str = "user") -> None:
    """Save the theme tag of a paper ('' or None clears it). source: 'user' (a human edit) or 'ai'
    (a draft tag of the theme clustering, FB-56)."""
    value = (theme or "").strip() or None
    conn = get_connection()
    try:
        conn.execute("UPDATE papers SET theme = ?, theme_source = ? WHERE citekey = ?",
                     (value, source if value else None, citekey))
        conn.commit()
    finally:
        conn.close()


def theme_notes() -> Dict[str, Dict[str, str]]:
    """{theme name: {"justification", "source"}} (FB-56)."""
    conn = get_connection()
    try:
        return {n: {"justification": j or "", "source": s or ""}
                for n, j, s in conn.execute("SELECT name, justification, source FROM themes")}
    except sqlite3.OperationalError:
        return {}
    finally:
        conn.close()


def set_theme_note(name: str, justification: Optional[str], source: str = "user") -> None:
    """Save (or with an empty name, ignore) the one-line justification of a theme."""
    name = (name or "").strip()
    if not name:
        return
    conn = get_connection()
    try:
        conn.execute("INSERT INTO themes(name, justification, source) VALUES (?, ?, ?) ON CONFLICT(name) DO UPDATE "
                     "SET justification = excluded.justification, source = excluded.source, "
                     "updated_at = datetime('now', 'localtime')", (name, (justification or "").strip(), source))
        conn.commit()
    finally:
        conn.close()


def delete_theme_note(name: str) -> None:
    conn = get_connection()
    try:
        conn.execute("DELETE FROM themes WHERE name = ?", (name,))
        conn.commit()
    finally:
        conn.close()


def rationales() -> Dict[str, str]:
    """{hypothesis key: the user's own rationale} (FB-61, model studio)."""
    conn = get_connection()
    try:
        return {k: v for k, v in conn.execute("SELECT key, text FROM hypothesis_rationales")}
    except sqlite3.OperationalError:
        return {}
    finally:
        conn.close()


def set_rationale(key: str, text: Optional[str]) -> None:
    """Save the user's rationale of one hypothesis; an empty text removes it."""
    conn = get_connection()
    try:
        if (text or "").strip():
            conn.execute("INSERT INTO hypothesis_rationales(key, text) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET "
                         "text = excluded.text, updated_at = datetime('now', 'localtime')", (key, text.strip()))
        else:
            conn.execute("DELETE FROM hypothesis_rationales WHERE key = ?", (key,))
        conn.commit()
    finally:
        conn.close()


def set_precheck_override(citekey: str, badge: Optional[str]) -> None:
    """The user's answer to the page-1 design pre-check (good / partial / none, None clears it)."""
    conn = get_connection()
    try:
        conn.execute("UPDATE papers SET precheck_override = ? WHERE citekey = ?",
                     (badge if badge in ("good", "partial", "none") else None, citekey))
        conn.commit()
    finally:
        conn.close()


ROLE_CHOICES = ("antecedent", "mediator", "moderator", "outcome", "mediator_outcome", "trait")


def role_overrides() -> Dict[str, str]:
    """{construct name: role} chosen by the user (core/roles.py ROLE_CHOICES)."""
    conn = get_connection()
    try:
        return {n: r for n, r in conn.execute("SELECT name, role FROM construct_roles")}
    except sqlite3.OperationalError:     # database older than init_db of this version
        return {}
    finally:
        conn.close()


def set_role_override(name: str, role: Optional[str]) -> None:
    """Save the user's role of a construct; None / '' / 'auto' removes it (back to the rule)."""
    conn = get_connection()
    try:
        if role in ROLE_CHOICES:
            conn.execute("INSERT INTO construct_roles(name, role) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET "
                         "role = excluded.role, updated_at = datetime('now', 'localtime')", (name, role))
        else:
            conn.execute("DELETE FROM construct_roles WHERE name = ?", (name,))
        conn.commit()
    finally:
        conn.close()


def backfill_paper_meta() -> int:
    """Fill design / theories / controls of papers extracted before prompt v5 (from their saved
    extraction_json; old extractions have theories only). Returns the number of papers updated."""
    conn = get_connection()
    n = 0
    try:
        for citekey, raw in conn.execute(
                "SELECT citekey, extraction_json FROM papers WHERE extraction_json IS NOT NULL "
                "AND theories IS NULL AND design IS NULL").fetchall():
            try:
                design, theories, controls = paper_meta(json.loads(raw))
            except (ValueError, AttributeError):
                continue
            if design or theories or controls:
                conn.execute("UPDATE papers SET design = ?, theories = ?, controls = ? WHERE citekey = ?",
                             (design, theories, controls, citekey))
                n += 1
        conn.commit()
    finally:
        conn.close()
    return n


# ------------------------------------------------------------ relationships
REL_FIELDS = [
    "hypothesis_id", "iv", "iv_measure", "dv", "dv_measure", "mediator", "moderator",
    "relation_type", "functional_form", "structural_role", "estimator",
    "is_main_or_robustness", "page", "quote",
    "study_id", "conditions", "sample", "effect_size",  # prompt v4
    "target_hypothesis", "table_ref", "quote_type",     # prompt v5
    "group_note",                                       # prompt v5.1
]


def _replace_relationships(conn: sqlite3.Connection, citekey: str,
                           relationships: List[Dict], source: str) -> int:
    """Delete the old rows of one paper and insert the new ones (no commit here)."""
    conn.execute("DELETE FROM relationships WHERE citekey = ?", (citekey,))
    cols = ", ".join(REL_FIELDS)
    marks = ", ".join("?" for _ in REL_FIELDS)
    for row_no, rel in enumerate(relationships, start=1):
        conn.execute(
            f"INSERT INTO relationships (citekey, row_no, {cols}, source) VALUES (?, ?, {marks}, ?)",
            (citekey, row_no, *[rel.get(f) for f in REL_FIELDS], source),
        )
    return len(relationships)


def sync_relationships_from_extractions() -> Dict[str, int]:
    """Copy relationships from papers.extraction_json for papers that have an
    extraction but no rows yet. Safe to run many times: papers that already have
    rows are skipped, so nothing is duplicated and approvals are kept.
    Returns {citekey: rows added}; a paper whose JSON cannot be read gets -1."""
    conn = get_connection()
    added: Dict[str, int] = {}
    try:
        todo = conn.execute(
            """SELECT citekey, extraction_json FROM papers
               WHERE extraction_json IS NOT NULL
                 AND citekey NOT IN (SELECT DISTINCT citekey FROM relationships)"""
        ).fetchall()
        for citekey, raw in todo:
            try:
                rels = json.loads(raw).get("tested_relationships", [])
            except (ValueError, AttributeError):
                added[citekey] = -1
                continue
            added[citekey] = _replace_relationships(conn, citekey, rels, "app")
        conn.commit()
    finally:
        conn.close()
    return added


def verify_pending_quotes(citekey: Optional[str] = None) -> int:
    """Check the quotes of rows not checked yet (verify_status IS NULL).
    Rows already checked are left alone. Returns the number of rows checked.
    If rapidfuzz is not installed, nothing is checked and the app keeps working."""
    try:
        from core.verify import verify_quote
    except ImportError as e:
        print(f"Quote check skipped ({e}). Run: pip install rapidfuzz")
        return 0

    conn = get_connection()
    try:
        sql = "SELECT id, citekey, page, quote FROM relationships WHERE verify_status IS NULL"
        args: tuple = ()
        if citekey:
            sql += " AND citekey = ?"
            args = (citekey,)
        rows = conn.execute(sql, args).fetchall()
        page_cache: Dict[str, Dict[int, str]] = {}
        for rel_id, key, page, quote in rows:
            if key not in page_cache:
                page_cache[key] = dict(conn.execute(
                    "SELECT page_number, text FROM pages WHERE citekey = ?", (key,)))
            status, score, found = verify_quote(quote, page, page_cache[key])
            conn.execute(
                "UPDATE relationships SET verify_status = ?, verify_score = ?, verified_page = ? WHERE id = ?",
                (status, score, found, rel_id),
            )
        conn.commit()
    finally:
        conn.close()
    return len(rows)



def recheck_quotes(citekey: Optional[str] = None) -> int:
    """Check the quotes of ALL rows again (e.g. after core/verify.py changed).
    Only the three verify columns change; approvals and edits are kept."""
    conn = get_connection()
    try:
        if citekey:
            conn.execute("UPDATE relationships SET verify_status = NULL WHERE citekey = ?", (citekey,))
        else:
            conn.execute("UPDATE relationships SET verify_status = NULL")
        conn.commit()
    finally:
        conn.close()
    return verify_pending_quotes(citekey)


# ------------------------------------------------------------ broken characters
# Before the fix in core/extract_openrouter.py, UTF-8 text from OpenRouter was read as
# ISO-8859-1 (latin-1), so "β" was saved as "Î²" and "–" as "â€“". Reading the
# broken text back as latin-1 bytes and decoding them as UTF-8 gives the original exactly.
REL_TEXT_FIELDS = ["hypothesis_id", "iv", "iv_measure", "dv", "dv_measure", "mediator",
                   "moderator", "estimator", "quote"]


def repair_mojibake(text):
    """Return the repaired text, or the same text when it is not broken this way.
    Plain ASCII never changes. Text that cannot be latin-1 encoded (e.g. a real "β"),
    or whose bytes are not valid UTF-8 (e.g. a real "é" alone), is left as it is."""
    if not isinstance(text, str) or text.isascii():
        return text
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def _repair_json_value(value):
    if isinstance(value, str):
        return repair_mojibake(value)
    if isinstance(value, list):
        return [_repair_json_value(v) for v in value]
    if isinstance(value, dict):
        return {k: _repair_json_value(v) for k, v in value.items()}
    return value


def repair_broken_characters() -> Dict[str, int]:
    """Repair broken characters in extraction_json and in the relationships table.
    Rows are updated in place (approvals kept); repaired rows get their quote checked
    again. Returns {citekey: number of repaired relationship rows}. Safe to run many times."""
    conn = get_connection()
    fixed: Dict[str, int] = {}
    try:
        for citekey, raw in conn.execute(
                "SELECT citekey, extraction_json FROM papers WHERE extraction_json IS NOT NULL").fetchall():
            try:
                data = json.loads(raw)
            except ValueError:
                continue
            repaired = _repair_json_value(data)
            if repaired != data:
                conn.execute("UPDATE papers SET extraction_json = ? WHERE citekey = ?",
                             (json.dumps(repaired, ensure_ascii=False), citekey))
        cols = ", ".join(REL_TEXT_FIELDS)
        for row in conn.execute(f"SELECT id, citekey, {cols} FROM relationships").fetchall():
            rel_id, citekey, values = row[0], row[1], row[2:]
            new_values = [repair_mojibake(v) for v in values]
            if list(values) != new_values:
                sets = ", ".join(f"{c} = ?" for c in REL_TEXT_FIELDS)
                conn.execute(f"UPDATE relationships SET {sets}, verify_status = NULL WHERE id = ?",
                             (*new_values, rel_id))
                fixed[citekey] = fixed.get(citekey, 0) + 1
        conn.commit()
    finally:
        conn.close()
    verify_pending_quotes()
    return fixed


# ------------------------------------------------------------ review tab (step 4)
# Columns the user may change in the review tab. citekey, row_no and the verify columns
# are never written from there.
EDITABLE_REL_FIELDS = ["approved", "hypothesis_id", "iv", "iv_measure", "dv", "dv_measure",
                       "mediator", "moderator", "relation_type", "functional_form",
                       "structural_role", "estimator", "is_main_or_robustness", "page", "quote",
                       "study_id", "conditions", "sample", "effect_size"]
RECHECK_FIELDS = {"page", "quote"}  # changing these means the quote must be checked again


def update_relationships(changes: Dict[int, Dict]) -> Dict[str, int]:
    """Save edits from the review tab: {relationship id: {column: new value}}.
    Unknown columns are ignored. A row whose content changed (not only 'approved') gets
    source = 'edited'; a row whose quote or page changed gets its quote checked again.
    Returns {"updated": rows written, "rechecked": rows checked again}."""
    updated, recheck_keys = 0, set()
    conn = get_connection()
    try:
        for rel_id, cols in changes.items():
            cols = {c: v for c, v in cols.items() if c in EDITABLE_REL_FIELDS}
            if not cols:
                continue
            if "approved" in cols:
                cols["approved"] = 1 if cols["approved"] else 0
                cols["review_source"] = "user"     # FB-57: a human decision, never overwritten by the rule
            if "page" in cols:
                cols["page"] = int(cols["page"]) if cols["page"] not in (None, "") else None
            sets = [f"{c} = ?" for c in cols]
            values = list(cols.values())
            if set(cols) - {"approved", "review_source"}:
                sets.append("source = 'edited'")
            if set(cols) & RECHECK_FIELDS:
                sets.append("verify_status = NULL")
            cur = conn.execute(f"UPDATE relationships SET {', '.join(sets)} WHERE id = ?",
                               (*values, int(rel_id)))
            if cur.rowcount:
                updated += 1
                if set(cols) & RECHECK_FIELDS:
                    key = conn.execute("SELECT citekey FROM relationships WHERE id = ?",
                                       (int(rel_id),)).fetchone()[0]
                    recheck_keys.add(key)
        conn.commit()
    finally:
        conn.close()
    rechecked = sum(verify_pending_quotes(k) for k in sorted(recheck_keys))
    return {"updated": updated, "rechecked": rechecked}


def approve_verified(citekey: str) -> int:
    """Tick 'approved' on every VERIFIED or PAGE_FIXED row of a paper. Returns rows changed."""
    conn = get_connection()
    try:
        cur = conn.execute(
            """UPDATE relationships SET approved = 1, review_source = 'user'
               WHERE citekey = ? AND approved = 0
                 AND verify_status IN ('VERIFIED', 'PAGE_FIXED')""", (citekey,))
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def set_auto_approved(ids: Iterable[int]) -> int:
    """FB-57: approve rows by the deterministic rule of core/flags.py (review_source = 'auto').
    Rows a human already decided on (review_source = 'user') are never touched."""
    ids = [int(i) for i in ids]
    if not ids:
        return 0
    conn = get_connection()
    try:
        n = 0
        for i in ids:
            n += conn.execute("UPDATE relationships SET approved = 1, review_source = 'auto' "
                              "WHERE id = ? AND COALESCE(review_source, '') <> 'user'", (i,)).rowcount
        conn.commit()
        return n
    finally:
        conn.close()


def count_approved() -> Dict[str, int]:
    """{citekey: number of approved relationships} (papers with none are left out)."""
    conn = get_connection()
    try:
        return dict(conn.execute(
            "SELECT citekey, COUNT(*) FROM relationships WHERE approved = 1 GROUP BY citekey"))
    finally:
        conn.close()


def get_page_text(citekey: str, page_number: int) -> Optional[str]:
    """Text of one PDF page (as read by PyMuPDF), or None."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT text FROM pages WHERE citekey = ? AND page_number = ?",
                           (citekey, page_number)).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


# ------------------------------------------------------------ "to read" list (step 1b)
CANDIDATE_FIELDS = ["openalex_id", "doi", "title", "year", "journal", "cited_by_count", "work_type",
                    "direction", "seed_doi", "score", "oa_pdf_url", "oa_url"]


def save_candidates(rows: List[Dict], seed_doi: str) -> int:
    """Add papers to the 'to read' list (rows from core.openalex). A paper already in the
    list keeps its note and date; its numbers are refreshed. Returns the number of new rows."""
    conn = get_connection()
    new = 0
    try:
        for r in rows:
            if not r.get("openalex_id"):
                continue
            values = {f: r.get(f) for f in CANDIDATE_FIELDS}
            values["seed_doi"] = seed_doi
            exists = conn.execute("SELECT 1 FROM candidates WHERE openalex_id = ?",
                                  (values["openalex_id"],)).fetchone()
            if exists:
                sets = ", ".join(f"{f} = ?" for f in CANDIDATE_FIELDS if f != "openalex_id")
                conn.execute(f"UPDATE candidates SET {sets} WHERE openalex_id = ?",
                             (*[values[f] for f in CANDIDATE_FIELDS if f != "openalex_id"],
                              values["openalex_id"]))
            else:
                cols = ", ".join(CANDIDATE_FIELDS)
                conn.execute(f"INSERT INTO candidates ({cols}) VALUES ({', '.join('?' * len(CANDIDATE_FIELDS))})",
                             [values[f] for f in CANDIDATE_FIELDS])
                new += 1
        conn.commit()
    finally:
        conn.close()
    return new


def list_candidates() -> List[Dict]:
    """The 'to read' list, best score first, with in_library = True when a paper with the
    same DOI is already in the library."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute("SELECT * FROM candidates ORDER BY score DESC, cited_by_count DESC")]
        lib = library_dois(conn)
    finally:
        conn.close()
    for r in rows:
        r["in_library"] = bool(r.get("doi")) and r["doi"].lower() in lib
    return rows


def delete_candidates(openalex_ids: List[str]) -> int:
    conn = get_connection()
    try:
        cur = conn.executemany("DELETE FROM candidates WHERE openalex_id = ?", [(i,) for i in openalex_ids])
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def library_dois(conn: Optional[sqlite3.Connection] = None) -> Set[str]:
    """DOIs (lower case) of the papers in the library."""
    own = conn is None
    conn = conn or get_connection()
    try:
        return {r[0].strip().lower() for r in conn.execute("SELECT doi FROM papers WHERE doi IS NOT NULL")
                if r[0] and r[0].strip()}
    finally:
        if own:
            conn.close()


# ------------------------------------------------------------ edit / delete a paper
CITEKEY_RE = r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,79}$"


def get_paper(citekey: str) -> Optional[Dict]:
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM papers WHERE citekey = ?", (citekey,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def paper_counts(citekey: str) -> Dict[str, int]:
    """{'pages', 'relationships', 'approved'} of one paper (what a delete would remove)."""
    conn = get_connection()
    try:
        pages = conn.execute("SELECT COUNT(*) FROM pages WHERE citekey = ?", (citekey,)).fetchone()[0]
        rels, appr = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(approved), 0) FROM relationships WHERE citekey = ?",
            (citekey,)).fetchone()
        return {"pages": pages, "relationships": rels, "approved": appr}
    finally:
        conn.close()


def doi_owner(doi: str, except_citekey: Optional[str] = None) -> Optional[str]:
    """citekey of the paper that already has this DOI (case-insensitive), if any."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT citekey FROM papers WHERE LOWER(TRIM(doi)) = LOWER(TRIM(?)) AND citekey != ?",
                           (doi, except_citekey or "")).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def update_paper_info(citekey: str, title: str, authors: str, year: Optional[int], journal: str,
                      doi: str) -> None:
    """Save the editable descriptive fields of a paper (the caller checks the DOI first)."""
    conn = get_connection()
    try:
        conn.execute("UPDATE papers SET title = ?, authors = ?, year = ?, journal = ?, doi = ? WHERE citekey = ?",
                     (title, authors, year, journal, doi, citekey))
        conn.commit()
    finally:
        conn.close()


def rename_paper(old: str, new: str, papers_dir: Path) -> Dict[str, int]:
    """Change a paper's ID everywhere: papers, pages, relationships (approvals kept) and the
    PDF copy in papers_dir. All database changes are made in one transaction.
    Raises ValueError for a bad or already used ID. Returns {'pages', 'relationships'}."""
    import re
    new = (new or "").strip()
    if not re.match(CITEKEY_RE, new):
        raise ValueError("bad_id")
    if new == old:
        return {"pages": 0, "relationships": 0}
    if new.lower() in {k.lower() for k in existing_citekeys() if k != old}:
        raise ValueError("id_taken")
    old_pdf, new_pdf = Path(papers_dir) / f"{old}.pdf", Path(papers_dir) / f"{new}.pdf"
    if new_pdf.exists() and new_pdf.resolve() != old_pdf.resolve():
        raise ValueError("id_taken")
    # foreign keys are switched off on this connection only, so the parent ID and the child
    # rows can be changed in one transaction; a check afterwards makes sure nothing is left over
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        with conn:
            conn.execute("UPDATE papers SET citekey = ?, pdf_filename = ? WHERE citekey = ?",
                         (new, f"{new}.pdf", old))
            n_pages = conn.execute("UPDATE pages SET citekey = ? WHERE citekey = ?", (new, old)).rowcount
            n_rels = conn.execute("UPDATE relationships SET citekey = ? WHERE citekey = ?", (new, old)).rowcount
            if conn.execute("PRAGMA foreign_key_check").fetchall():
                raise RuntimeError("foreign key check failed after rename")
    finally:
        conn.close()
    if old_pdf.exists():
        old_pdf.rename(new_pdf)
    return {"pages": n_pages, "relationships": n_rels}


def delete_paper(citekey: str, papers_dir: Path, deleted_dir: Path, cascade: bool = True) -> Dict:
    """Delete a paper with its pages and relationships (no ON DELETE CASCADE, see init_db).
    cascade=True also removes the variables, constructs and families that no relationship uses
    any more (core/cleanup.py, after a backup copy of the database).
    The PDF copy is not destroyed: it is moved to deleted_dir. Returns the counts, the new PDF
    path (or None) and, with cascade, the orphan counts ("variables", "constructs", "families")."""
    import time as _time
    counts = paper_counts(citekey)
    backup = None
    if cascade:
        from core.cleanup import backup_db
        backup = backup_db("before_delete")
    conn = get_connection()
    try:
        with conn:
            conn.execute("DELETE FROM relationships WHERE citekey = ?", (citekey,))
            conn.execute("DELETE FROM pages WHERE citekey = ?", (citekey,))
            conn.execute("DELETE FROM papers WHERE citekey = ?", (citekey,))
    finally:
        conn.close()
    moved = None
    pdf = Path(papers_dir) / f"{citekey}.pdf"
    if pdf.exists():
        Path(deleted_dir).mkdir(parents=True, exist_ok=True)
        moved = Path(deleted_dir) / f"{citekey}_{_time.strftime('%Y%m%d_%H%M%S')}.pdf"
        pdf.rename(moved)
    out = {**counts, "pdf": str(moved) if moved else None, "backup": backup}
    if cascade:
        from core.cleanup import purge_orphans
        purged = purge_orphans(backup=False)   # the backup above was taken before the delete
        out.update({k: purged[k] for k in ("variables", "constructs", "families")})
    return out


# ------------------------------------------------------------ step 3: constructs and variables
def list_variables() -> Dict[str, Dict]:
    """{var_key: row} of the variables table."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    try:
        return {r["var_key"]: dict(r) for r in conn.execute("SELECT * FROM variables")}
    finally:
        conn.close()


def save_variables(rows: List[Dict]) -> int:
    """Insert or update variable rows: var_key, raw_name, measure, construct, polarity, status,
    source, ai_definition (missing keys keep their old value). Confirmed rows make sure their
    construct is in the dictionary. Returns the number of rows written."""
    fields = ["raw_name", "measure", "construct", "polarity", "status", "source", "ai_definition"]
    conn = get_connection()
    n = 0
    try:
        with conn:
            for r in rows:
                old = conn.execute("SELECT * FROM variables WHERE var_key = ?", (r["var_key"],)).fetchone()
                if old is None:
                    conn.execute(
                        "INSERT INTO variables (var_key, raw_name, measure, construct, polarity, status, source, "
                        "ai_definition) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (r["var_key"], r.get("raw_name") or "", r.get("measure"), r.get("construct"),
                         int(r.get("polarity") or 1), r.get("status") or "suggested", r.get("source"),
                         r.get("ai_definition")))
                else:
                    sets = [f"{f} = ?" for f in fields if f in r]
                    vals = [int(r[f] or 1) if f == "polarity" else r[f] for f in fields if f in r]
                    if sets:
                        conn.execute(f"UPDATE variables SET {', '.join(sets)}, updated_at = datetime('now', 'localtime') "
                                     "WHERE var_key = ?", (*vals, r["var_key"]))
                n += 1
                if r.get("status") == "confirmed" and (r.get("construct") or "").strip():
                    name = r["construct"].strip()
                    if not conn.execute("SELECT 1 FROM constructs WHERE name = ?", (name,)).fetchone():
                        conn.execute("INSERT INTO constructs (name, definition) VALUES (?, ?)",
                                     (name, r.get("ai_definition") or ""))
    finally:
        conn.close()
    return n


def list_constructs() -> List[Dict]:
    """Dictionary rows (name, definition, family, family_polarity, family_status, family_source,
    merge_into) with n_variables = confirmed variables using the construct and examples = up to
    3 of their raw names."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute(
            """SELECT c.name, c.definition, c.family, c.family_polarity, c.family_status, c.family_source,
                      c.merge_into,
                      (SELECT COUNT(*) FROM variables v WHERE v.construct = c.name COLLATE NOCASE
                                                          AND v.status = 'confirmed') AS n_variables
               FROM constructs c ORDER BY c.name COLLATE NOCASE""")]
        for r in rows:
            names = [x[0] for x in conn.execute(
                "SELECT DISTINCT raw_name FROM variables WHERE construct = ? COLLATE NOCASE AND status = 'confirmed' "
                "ORDER BY raw_name LIMIT 3", (r["name"],))]
            r["examples"] = ", ".join(names)
        return rows
    finally:
        conn.close()


FAMILY_FIELDS = ("family", "family_polarity", "family_status", "family_source", "merge_into")


def save_construct_families(rows: List[Dict]) -> int:
    """Update the family columns of constructs. Each row: {name, and any of family, family_polarity,
    family_status, family_source, merge_into, family_definition}. A confirmed family is added to
    the families table (with its definition if new). Returns the number of constructs updated."""
    conn = get_connection()
    n = 0
    try:
        with conn:
            for r in rows:
                vals = {f: r[f] for f in FAMILY_FIELDS if f in r}
                if "family" in vals:
                    vals["family"] = (vals["family"] or "").strip() or None
                if "family_polarity" in vals:
                    vals["family_polarity"] = -1 if str(vals["family_polarity"]).strip() in ("-1", "-") else 1
                if "merge_into" in vals:
                    vals["merge_into"] = (vals["merge_into"] or "").strip() or None
                if vals:
                    cur = conn.execute(f"UPDATE constructs SET {', '.join(f + ' = ?' for f in vals)} WHERE name = ?",
                                       (*vals.values(), r["name"]))
                    n += cur.rowcount
                fam = (r.get("family") or "").strip()
                if fam:
                    known = conn.execute("SELECT name, definition FROM families WHERE name = ?", (fam,)).fetchone()
                    definition = (r.get("family_definition") or "").strip()
                    if r.get("family_status") == "confirmed" and not known:
                        conn.execute("INSERT INTO families (name, definition) VALUES (?, ?)", (fam, definition))
                    elif known and definition and not (known[1] or "").strip():
                        conn.execute("UPDATE families SET definition = ? WHERE name = ?", (definition, fam))
                    elif not known and definition:
                        # suggested family: keep its definition so it is there when confirmed
                        conn.execute("INSERT INTO families (name, definition) VALUES (?, ?)", (fam, definition))
    finally:
        conn.close()
    return n


def list_families() -> List[Dict]:
    """Families used by at least one construct with a CONFIRMED family: name, definition,
    n_constructs, constructs (names)."""
    conn = get_connection()
    try:
        out = []
        for name, definition in conn.execute("SELECT name, definition FROM families ORDER BY name COLLATE NOCASE"):
            members = [x[0] for x in conn.execute(
                "SELECT name FROM constructs WHERE family = ? COLLATE NOCASE AND family_status = 'confirmed' "
                "ORDER BY name COLLATE NOCASE", (name,))]
            if members:
                out.append({"name": name, "definition": definition or "", "n_constructs": len(members),
                            "constructs": ", ".join(members)})
        return out
    finally:
        conn.close()


def family_names() -> List[str]:
    """All names in the families table (suggested ones included), for pick lists."""
    conn = get_connection()
    try:
        return [x[0] for x in conn.execute("SELECT name FROM families ORDER BY name COLLATE NOCASE")]
    finally:
        conn.close()


def rename_family(old: str, new: str) -> str:
    """Rename a family; if `new` exists already the two are merged. Returns renamed/merged/same."""
    new = (new or "").strip()
    if not new or new == old:
        return "same"
    conn = get_connection()
    try:
        with conn:
            target = conn.execute("SELECT name FROM families WHERE name = ?", (new,)).fetchone()
            if target and target[0].lower() != old.lower():
                conn.execute("UPDATE constructs SET family = ? WHERE family = ? COLLATE NOCASE", (target[0], old))
                conn.execute("DELETE FROM families WHERE name = ?", (old,))
                return "merged"
            conn.execute("UPDATE families SET name = ? WHERE name = ?", (new, old))
            conn.execute("UPDATE constructs SET family = ? WHERE family = ? COLLATE NOCASE", (new, old))
            return "renamed"
    finally:
        conn.close()


def set_family_definition(name: str, definition: str) -> None:
    conn = get_connection()
    try:
        with conn:
            conn.execute("UPDATE families SET definition = ? WHERE name = ?", (definition, name))
    finally:
        conn.close()


def family_map() -> Dict[str, Dict]:
    """{construct name (lower case): {'family', 'polarity'}} for CONFIRMED families only."""
    conn = get_connection()
    try:
        return {name.lower(): {"family": fam, "polarity": -1 if pol == -1 else 1}
                for name, fam, pol in conn.execute(
                    "SELECT name, family, family_polarity FROM constructs "
                    "WHERE family_status = 'confirmed' AND COALESCE(TRIM(family), '') != ''")}
    finally:
        conn.close()


def rename_construct(old: str, new: str) -> str:
    """Rename a construct; if `new` already exists (any case) the two are MERGED.
    All variables follow. Returns 'renamed', 'merged' or 'same'."""
    new = (new or "").strip()
    if not new or new == old:
        return "same"
    conn = get_connection()
    try:
        with conn:
            target = conn.execute("SELECT name FROM constructs WHERE name = ? AND name != ? COLLATE BINARY",
                                  (new, old)).fetchone()
            if target and target[0].lower() != old.lower():
                conn.execute("UPDATE variables SET construct = ? WHERE construct = ? COLLATE NOCASE", (target[0], old))
                conn.execute("DELETE FROM constructs WHERE name = ? COLLATE BINARY", (old,))
                # other suggestions that pointed at the old name now point at the target
                conn.execute("UPDATE constructs SET merge_into = ? WHERE merge_into = ? COLLATE NOCASE", (target[0], old))
                conn.execute("UPDATE constructs SET merge_into = NULL WHERE merge_into = name COLLATE NOCASE")
                return "merged"
            conn.execute("UPDATE constructs SET name = ? WHERE name = ? COLLATE BINARY", (new, old))
            conn.execute("UPDATE variables SET construct = ? WHERE construct = ? COLLATE NOCASE", (new, old))
            conn.execute("UPDATE constructs SET merge_into = ? WHERE merge_into = ? COLLATE NOCASE", (new, old))
            return "renamed"
    finally:
        conn.close()


def merge_constructs(source: str, target: str, flip: bool = False) -> int:
    """Merge construct `source` INTO `target`: every variable of source follows (with its status).
    flip=True when the two are measured in opposite directions (source = the opposite of target):
    the polarity of the moved variables is reversed. The source's definition fills an empty target
    definition; the source leaves the dictionary. Returns the number of variables moved."""
    source, target = (source or "").strip(), (target or "").strip()
    if not source or not target or source.lower() == target.lower():
        return 0
    conn = get_connection()
    try:
        with conn:
            if not conn.execute("SELECT 1 FROM constructs WHERE name = ?", (target,)).fetchone():
                conn.execute("INSERT INTO constructs (name, definition) VALUES (?, '')", (target,))
            src_def = conn.execute("SELECT definition FROM constructs WHERE name = ?", (source,)).fetchone()
            if src_def and (src_def[0] or "").strip():
                conn.execute("UPDATE constructs SET definition = ? WHERE name = ? AND COALESCE(TRIM(definition), '') = ''",
                             (src_def[0], target))
            sql = "UPDATE variables SET construct = ?, updated_at = datetime('now', 'localtime')"
            if flip:
                sql += ", polarity = -polarity"
            moved = conn.execute(sql + " WHERE construct = ? COLLATE NOCASE", (target, source)).rowcount
            conn.execute("DELETE FROM constructs WHERE name = ? COLLATE NOCASE", (source,))
            conn.execute("UPDATE constructs SET merge_into = ? WHERE merge_into = ? COLLATE NOCASE", (target, source))
            conn.execute("UPDATE constructs SET merge_into = NULL WHERE merge_into = name COLLATE NOCASE")
            return moved
    finally:
        conn.close()


def set_construct_definition(name: str, definition: str) -> None:
    conn = get_connection()
    try:
        with conn:
            conn.execute("UPDATE constructs SET definition = ? WHERE name = ?", (definition, name))
    finally:
        conn.close()


def approved_relationships() -> List[Dict]:
    """Approved rows only: the official data for normalization and the graph."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM relationships WHERE approved = 1 ORDER BY citekey, row_no")]
    finally:
        conn.close()

def list_relationships(citekey: Optional[str] = None) -> List[Dict]:
    """All relationships (or those of one paper), in paper order."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    sql = "SELECT * FROM relationships"
    args: tuple = ()
    if citekey:
        sql += " WHERE citekey = ?"
        args = (citekey,)
    rows = conn.execute(sql + " ORDER BY citekey, row_no", args).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def count_relationships() -> Dict[str, int]:
    """{citekey: number of relationships} for papers that have any."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT citekey, COUNT(*) FROM relationships GROUP BY citekey ORDER BY citekey"
    ).fetchall()
    conn.close()
    return dict(rows)


def update_original_path(citekey: str, original_path: str) -> None:
    conn = get_connection()
    conn.execute("UPDATE papers SET original_path = ? WHERE citekey = ?", (original_path, citekey))
    conn.commit()
    conn.close()


def list_papers() -> List[Dict]:
    """All papers, newest year first. 'extracted' is True when the AI analysis is done."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """SELECT p.journal, p.year, p.title, p.authors, p.citekey,
                  p.extracted_at IS NOT NULL AS extracted, p.extracted_at,
                  p.first_author, p.pdf_filename, p.original_path, p.doi, p.design, p.sample_n,
                  (SELECT COUNT(*) FROM pages g WHERE g.citekey = p.citekey) AS pages
           FROM papers p ORDER BY p.year DESC, p.citekey"""
    ).fetchall()
    conn.close()
    return [{**dict(r), "extracted": bool(r["extracted"])} for r in rows]


if __name__ == "__main__":
    init_db()
    print(f"Database initialized: {DB_PATH}")


def save_approved_gap(card: Dict, question: str = "") -> bool:
    """Store one approved / edited Gap Card. True if it is new, False if this gap was saved before
    (the first version is kept; nothing is overwritten)."""
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT OR IGNORE INTO approved_gaps (gap_id, gap_type, x, y, title, description, "
            "research_question, novelty_label, status, question, card_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (card["gap_id"], card["gap_type"], card.get("x"), card.get("y"), card["title"],
             card["description"], card["research_question"], card.get("novelty_label"), card["status"],
             question, json.dumps(card, ensure_ascii=False)))
        conn.commit()
        return cur.rowcount == 1
    finally:
        conn.close()


def list_approved_gaps() -> List[Dict]:
    """Approved gaps, oldest first; the full card is under 'card'."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute("SELECT * FROM approved_gaps ORDER BY created_at, gap_id")]
    finally:
        conn.close()
    for r in rows:
        r["card"] = json.loads(r.pop("card_json"))
    return rows


def save_research_model(thread_id: str, model: Dict) -> bool:
    """Store one approved research model; False if this run was saved before."""
    conn = get_connection()
    try:
        cur = conn.execute("INSERT OR IGNORE INTO research_models (thread_id, gap_id, model_json) VALUES (?, ?, ?)",
                           (thread_id, model["gap_id"], json.dumps(model, ensure_ascii=False)))
        conn.commit()
        return cur.rowcount == 1
    finally:
        conn.close()


def list_research_models() -> List[Dict]:
    """Approved research models, newest first; the full model is under 'model'."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute("SELECT * FROM research_models ORDER BY created_at DESC, thread_id DESC")]
    finally:
        conn.close()
    for r in rows:
        r["model"] = json.loads(r.pop("model_json"))
    return rows
