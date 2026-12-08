from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from contextlib import ExitStack, closing, contextmanager
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from core import db, scout_store


JOURNAL_ABBREVIATIONS = {
    "mis quarterly": "MISQ",
    "management information systems quarterly": "MISQ",
    "information systems research": "ISR",
    "journal of management information systems": "JMIS",
    "journal of the association for information systems": "JAIS",
    "european journal of information systems": "EJIS",
    "academy of management journal": "AMJ",
    "academy of management review": "AMR",
    "journal of management": "JOM",
    "journal of management studies": "JMS",
    "strategic management journal": "SMJ",
    "organization science": "OS",
    "tourism management": "TM",
    "annals of tourism research": "ATR",
    "journal of hospitality and tourism technology": "JHTT",
    "tourism review": "TR",
    "current issues in tourism": "CIT",
    "journal of travel research": "JTR",
    "international journal of hospitality management": "IJHM",
    "journal of sustainable tourism": "JST",
}
SOURCE_TYPES = {"scout", "snowball", "manual"}
WINDOWS_FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
WINDOWS_DEVICE = re.compile(r"CON|PRN|AUX|NUL|COM[1-9\u00b9\u00b2\u00b3]|LPT[1-9\u00b9\u00b2\u00b3]", re.IGNORECASE)


class LibraryError(ValueError):
    def __init__(self, code, detail=None):
        self.code = code
        self.detail = detail
        super().__init__(*((code,) if detail is None else (code, detail)))


def _root(base_dir):
    if base_dir is None:
        base_dir = Path.home() / "Documents" / "REZ Scout" / "Projects"
    return Path(base_dir).resolve()


def _filename_part(value, limit):
    value = WINDOWS_FORBIDDEN.sub("_", value)
    value = re.sub(r"\s+", "_", value).strip(" ._")[:limit].rstrip(" ._")
    if WINDOWS_DEVICE.fullmatch(value.split(".")[0]):
        value = f"_{value}"
    return value


def pdf_filename(year, journal, title):
    words = re.findall(r"[^\W_]+", journal or "")
    key = " ".join(word.casefold() for word in words)
    abbreviation = JOURNAL_ABBREVIATIONS.get(key)
    if abbreviation is None:
        initials = "".join(word[0] for word in words)
        abbreviation = initials[:8].upper()
        if len(words) == 1 and words[0].isupper():
            abbreviation = words[0][:8]
    year_part = _filename_part(str(year or "nd"), 10) or "nd"
    return f"{year_part}_{abbreviation or 'NA'}_{_filename_part(title or '', 55) or 'Paper'}.pdf"


@contextmanager
def _connection(*, write=False):
    scout_store.ensure_tables()
    with closing(db.get_connection()) as conn, conn, ExitStack() as undo:
        conn.row_factory = sqlite3.Row
        if write:
            conn.execute("BEGIN IMMEDIATE")
        yield conn, undo
        conn.commit()
        undo.pop_all()


def _project(conn, project_id):
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise LibraryError("project_not_found", project_id)
    return dict(row)


def _paper(conn, paper_id):
    row = conn.execute("SELECT * FROM shortlist WHERE item_id = ? AND removed = 0", (paper_id,)).fetchone()
    if row is None:
        raise LibraryError("paper_not_found", paper_id)
    return row


def _project_name(conn, name, project_id=None):
    name = name.strip()
    if not name:
        raise LibraryError("project_name_required")
    if conn.execute("SELECT 1 FROM projects WHERE name = ? AND id IS NOT ?", (name, project_id)).fetchone():
        raise LibraryError("project_name_exists", name)
    return name


def _new_path(directory, filename, *, trash=False):
    path = directory / filename
    base = path
    suffix = datetime.now().strftime("%Y%m%d_%H%M%S_%f") if trash else ""
    number = 1
    while os.path.lexists(path):
        marker = f"{suffix}_{number}" if trash else str(number)
        path = base.with_name(f"{base.stem}_{marker}{base.suffix}")
        number += 1
    return path


def _managed_path(root, path):
    path = Path(path)
    if not path.resolve().is_relative_to(root) or path.is_symlink() or path.resolve() == root:
        raise LibraryError("invalid_managed_path", str(path))
    return path


def _move(source, destination, undo):
    # Reserve the name exclusively so a concurrently created file is never overwritten.
    with destination.open("xb"):
        pass
    try:
        source.replace(destination)
    except OSError:
        destination.unlink()
        raise
    undo.callback(destination.replace, source)


def create_project(name, *, base_dir=None):
    root = _root(base_dir)
    with _connection(write=True) as (conn, undo):
        name = _project_name(conn, name)
        folder = _filename_part(name, 60) or "Project"
        reserved = {row[0].casefold() for row in conn.execute("SELECT folder_name FROM projects")}
        root.mkdir(parents=True, exist_ok=True)
        reserved.update(path.name.casefold() for path in root.iterdir())
        reserved.add("_trash")
        path = root / folder
        number = 1
        while path.name.casefold() in reserved:
            path = root / f"{folder}_{number}"
            number += 1
        path.mkdir()
        undo.callback(path.rmdir)
        now = scout_store._now()
        cursor = conn.execute(
            "INSERT INTO projects (name, folder_name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (name, path.name, now, now),
        )
        return _project(conn, cursor.lastrowid)


def list_projects():
    with _connection() as (conn, _):
        return [dict(row) for row in conn.execute("SELECT * FROM projects ORDER BY name COLLATE NOCASE, id")]


def rename_project(project_id, name):
    """Rename the display name. The folder stays stable so saved PDF paths stay valid."""
    with _connection(write=True) as (conn, _):
        _project(conn, project_id)
        name = _project_name(conn, name, project_id)
        conn.execute("UPDATE projects SET name = ?, updated_at = ? WHERE id = ?",
                     (name, scout_store._now(), project_id))
        return _project(conn, project_id)


def delete_project(project_id):
    """Return papers to Inbox, retaining their PDF paths and the original folder."""
    with _connection(write=True) as (conn, _):
        _project(conn, project_id)
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))


def _check_duplicate(conn, paper_id, doi, title, year):
    duplicate = scout_store.duplicate_paper(conn, paper_id, doi, title, year)
    if duplicate:
        raise LibraryError("duplicate_paper", duplicate[1])


def save_library_paper(title, *, doi=None, year=None, journal="", authors="", source_type="manual"):
    title = title.strip()
    if not title:
        raise LibraryError("paper_title_required")
    if source_type not in SOURCE_TYPES:
        raise LibraryError("invalid_source_type", source_type)
    year = int(year) if year is not None else None
    with _connection(write=True) as (conn, _):
        paper_id = uuid4().hex
        _check_duplicate(conn, paper_id, doi, title, year)
        origin = "search" if source_type == "scout" else source_type
        conn.execute(
            """INSERT INTO shortlist (item_id, title, doi, year, journal, authors, origin, source_type, added_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (paper_id, title, doi, year, journal, authors, origin, source_type, scout_store._now()),
        )
        return dict(_paper(conn, paper_id))


def snowball_saved_ids(candidates, papers):
    """Find active Library matches using the shortlist duplicate rules."""
    item_ids, dois, titles, titles_without_doi = set(), set(), set(), set()
    for paper in papers:
        item_ids.add(paper["item_id"])
        doi = scout_store.normalize_doi(paper["doi"])
        title_year = (scout_store.normalize_title(paper["title"]), paper["year"])
        titles.add(title_year)
        if doi:
            dois.add(doi)
        else:
            titles_without_doi.add(title_year)
    saved = set()
    for paper in candidates:
        doi = paper["doi"]
        title_year = (scout_store.normalize_title(paper["title"]), paper["year"])
        title_matches = titles_without_doi if doi else titles
        if (paper.get("openalex_id") in item_ids or doi in dois
                or (title_year[0] and title_year[1] is not None and title_year in title_matches)):
            saved.add(paper["id"])
    return saved


def keep_snowball_papers(candidates, project_id):
    """Save new candidates directly into a project, skipping active duplicates atomically."""
    with _connection(write=True) as (conn, _):
        _project(conn, project_id)
        count = 0
        for paper in candidates:
            item_id = paper.get("openalex_id") or uuid4().hex
            title = paper["title"].strip()
            doi, year = paper["doi"], paper["year"]
            if not title or scout_store.duplicate_paper(conn, item_id, doi, title, year):
                continue
            cursor = conn.execute(
                """INSERT INTO shortlist
                   (item_id, title, doi, year, journal, authors, cited_by_count, abstract, oa_pdf_url, tier_badges,
                    origin, source_type, project_id, added_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'snowball', 'snowball', ?, ?)
                   ON CONFLICT(item_id) DO UPDATE SET
                       title = excluded.title, doi = excluded.doi, year = excluded.year,
                       journal = excluded.journal, authors = excluded.authors, cited_by_count = excluded.cited_by_count,
                       abstract = excluded.abstract, oa_pdf_url = excluded.oa_pdf_url, tier_badges = excluded.tier_badges,
                       origin = excluded.origin, source_type = excluded.source_type,
                       project_id = excluded.project_id, added_at = excluded.added_at, removed = 0
                   WHERE shortlist.removed = 1""",
                (item_id, title, doi, year, paper["journal"], paper.get("authors", ""), paper["cited_by_count"],
                 paper.get("abstract", ""), paper.get("oa_pdf_url", ""),
                 " · ".join(paper.get("tier_signals") or []), project_id, scout_store._now()),
            )
            count += cursor.rowcount
        return count


def undo_snowball_save(paper_id, project_id):
    """Undo an untouched Explorer save while preserving other Library entries."""
    with _connection(write=True) as (conn, _):
        cursor = conn.execute(
            """UPDATE shortlist SET removed = 1
               WHERE item_id = ? AND project_id = ? AND source_type = 'snowball' AND removed = 0
                 AND COALESCE(pdf_path, '') = '' AND COALESCE(read_status, 'unread') = 'unread'
                 AND COALESCE(starred, 0) = 0 AND COALESCE(note, '') = '' AND project_note = ''""",
            (paper_id, project_id),
        )
        return bool(cursor.rowcount)



def assign_papers_to_project(paper_ids, project_id, *, base_dir=None):
    """Assign a batch atomically. A None project_id sends the batch to Inbox."""
    root = _root(base_dir)
    with _connection(write=True) as (conn, undo):
        project = _project(conn, project_id) if project_id is not None else None
        papers = [_paper(conn, paper_id) for paper_id in dict.fromkeys(paper_ids)]
        for paper in papers:
            _check_duplicate(conn, paper["item_id"], paper["doi"], paper["title"], paper["year"])
        for paper in papers:
            _assign_paper(conn, undo, root, paper, project)
        return len(papers)


def _assign_paper(conn, undo, root, paper, project):
    path = paper["pdf_path"]
    if path and project:
        source = _managed_path(root, path)
        folder = _managed_path(root, root / project["folder_name"])
        if source.parent != folder:
            if not source.is_file():
                raise LibraryError("pdf_not_found", str(source))
            folder.mkdir(parents=True, exist_ok=True)
            destination = _new_path(folder, source.name)
            _move(source, destination, undo)
            path = str(destination)
            if paper["citekey"]:
                conn.execute("UPDATE papers SET original_path = ? WHERE citekey = ? AND original_path = ?",
                             (path, paper["citekey"], str(source.resolve())))
    conn.execute("UPDATE shortlist SET project_id = ?, pdf_path = ? WHERE item_id = ?",
                 (project["id"] if project else None, path, paper["item_id"]))


def update_project_paper(paper_id, project_id, *, starred, status, note, base_dir=None):
    """Save the dialog's project, note, and shared Reader fields together."""
    status = _canonical_status(status)
    with _connection(write=True) as (conn, undo):
        paper = _paper(conn, paper_id)
        project = _project(conn, project_id) if project_id is not None else None
        if paper["project_id"] != project_id:
            _check_duplicate(conn, paper_id, paper["doi"], paper["title"], paper["year"])
            _assign_paper(conn, undo, _root(base_dir), paper, project)
        conn.execute("UPDATE shortlist SET project_note = ?, starred = ? WHERE item_id = ?",
                     ((note or "").strip(), int(starred), paper_id))
        previous = "skimmed" if paper["read_status"] in ("reading", "skimming") else paper["read_status"] or "unread"
        if previous != status:
            _write_read_status(conn, paper_id, status)


def set_key_paper(paper_id, starred):
    with _connection(write=True) as (conn, _):
        _paper(conn, paper_id)
        conn.execute("UPDATE shortlist SET starred = ? WHERE item_id = ?", (int(starred), paper_id))


def attach_pdf(paper_id, pdf, *, base_dir=None, replace=False):
    """Attach PDF bytes or copy a local PDF path into the assigned project."""
    data = pdf if isinstance(pdf, bytes) else Path(pdf).read_bytes()
    if b"%PDF-" not in data[:1024]:
        raise LibraryError("invalid_pdf")
    digest = hashlib.sha256(data).hexdigest()
    root = _root(base_dir)
    with _connection(write=True) as (conn, undo):
        paper = _paper(conn, paper_id)
        if paper["project_id"] is None:
            raise LibraryError("paper_requires_project", paper_id)
        has_pdf = _has_pdf(paper["pdf_path"])
        duplicate = conn.execute(
            """SELECT title FROM shortlist WHERE pdf_sha256 = ? AND (item_id != ? OR ?)
               ORDER BY removed, item_id""",
            (digest, paper_id, has_pdf),
        ).fetchone()
        if duplicate:
            raise LibraryError("duplicate_pdf", duplicate["title"])
        if has_pdf:
            if not replace:
                raise LibraryError("paper_already_has_pdf", paper["title"])
            _trash_pdf(root, paper["pdf_path"], undo)
        project = _project(conn, paper["project_id"])
        folder = _managed_path(root, root / project["folder_name"])
        folder.mkdir(parents=True, exist_ok=True)
        path = _new_path(folder, pdf_filename(paper["year"], paper["journal"], paper["title"]))
        with path.open("xb") as output:
            undo.callback(path.unlink)
            output.write(data)
        conn.execute("UPDATE shortlist SET pdf_path = ?, pdf_sha256 = ? WHERE item_id = ?",
                     (str(path), digest, paper_id))
        return path


def _trash_pdf(root, pdf_path, undo):
    path = _managed_path(root, pdf_path)
    if path.is_file():
        trash = _managed_path(root, root / "_Trash")
        trash.mkdir(parents=True, exist_ok=True)
        _move(path, _new_path(trash, path.name, trash=True), undo)


def delete_paper(paper_id, *, base_dir=None):
    root = _root(base_dir)
    with _connection(write=True) as (conn, undo):
        paper = _paper(conn, paper_id)
        if paper["pdf_path"]:
            _trash_pdf(root, paper["pdf_path"], undo)
        for table in ("reader_fields", "read_log", "scout_drafts", "scout_translations"):
            conn.execute(f"DELETE FROM {table} WHERE item_id = ?", (paper_id,))
        conn.execute("DELETE FROM shortlist WHERE item_id = ?", (paper_id,))


def _canonical_status(status):
    if status in ("reading", "skimming"):
        return "skimmed"
    if status not in scout_store.STREAK_STATUSES and status != "unread":
        raise LibraryError("invalid_read_status", status)
    return status


def _write_read_status(conn, paper_id, status):
    conn.execute("UPDATE shortlist SET read_status = ? WHERE item_id = ?", (status, paper_id))
    if status in scout_store.STREAK_STATUSES:
        conn.execute("INSERT OR IGNORE INTO read_log (item_id, status, day) VALUES (?, ?, ?)",
                     (paper_id, status, scout_store._now()[:10]))


def set_read_status(paper_id, status):
    status = _canonical_status(status)
    with _connection(write=True) as (conn, _):
        _paper(conn, paper_id)
        _write_read_status(conn, paper_id, status)


def _has_pdf(path):
    return bool(path and Path(path).is_file())


def list_library_papers(project_id=None, *, inbox_only=False, search=None, pdf_filter=None,
                        read_status=None, source_type=None, quartile=None, sort_by="newest"):
    """List active shortlist papers. PDF filters are 'has_pdf' and 'missing_pdf'."""
    orderings = {
        "newest": "added_at DESC", "oldest": "added_at", "title": "title COLLATE NOCASE",
        "year": "year DESC", "citations": "COALESCE(cited_by_count, 0) DESC", "journal": "journal COLLATE NOCASE", "tier": "tier = 0, tier",
    }
    if sort_by not in orderings:
        raise LibraryError("invalid_sort", sort_by)
    if pdf_filter not in {None, "has_pdf", "missing_pdf"}:
        raise LibraryError("invalid_pdf_filter", pdf_filter)
    if read_status is not None:
        canonical = _canonical_status(read_status)
        read_status = "reading" if canonical == "skimmed" else canonical
    if source_type is not None and source_type not in SOURCE_TYPES:
        raise LibraryError("invalid_source_type", source_type)
    with _connection() as (conn, _):
        rows = conn.execute(f"SELECT * FROM shortlist WHERE removed = 0 ORDER BY {orderings[sort_by]}, item_id")
        results = []
        for row in rows:
            paper = dict(row)
            if inbox_only and paper["project_id"] is not None:
                continue
            if project_id is not None and paper["project_id"] != project_id:
                continue
            if search and not any(search.strip().casefold() in (paper[key] or "").casefold()
                                  for key in ("title", "authors", "doi", "journal")):
                continue
            status = paper["read_status"]
            paper["read_status"] = "reading" if status in ("skimmed", "skimming") else status or "unread"
            if read_status and paper["read_status"] != read_status:
                continue
            if source_type and paper["source_type"] != source_type:
                continue
            # Scout persists official and estimated quartiles as tier badges.
            if quartile and quartile.upper() not in re.findall(r"\bQ[1-4]\b", paper["tier_badges"] or ""):
                continue
            paper["has_pdf"] = _has_pdf(paper["pdf_path"])
            if pdf_filter and paper["has_pdf"] != (pdf_filter == "has_pdf"):
                continue
            results.append(paper)
        return results


def get_project_stats():
    """Return counts for each project, including empty projects."""
    with _connection() as (conn, _):
        stats = {}
        rows = conn.execute("""SELECT p.id, s.item_id, s.pdf_path, s.starred, s.read_status
            FROM projects p LEFT JOIN shortlist s ON s.project_id = p.id AND s.removed = 0""")
        for project_id, item_id, path, starred, status in rows:
            counts = stats.setdefault(project_id, dict(total_papers=0, pdf_count=0, key_paper_count=0, read_count=0))
            counts["total_papers"] += item_id is not None
            counts["pdf_count"] += _has_pdf(path)
            counts["key_paper_count"] += bool(starred)
            counts["read_count"] += status == "read"
        return stats


def get_library_kpis():
    with _connection() as (conn, _):
        conn.execute("BEGIN")
        project_count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        inbox_count = missing_pdf_count = ready_to_read_count = 0
        for project_id, path, status in conn.execute(
            "SELECT project_id, pdf_path, read_status FROM shortlist WHERE removed = 0"
        ):
            has_pdf = _has_pdf(path)
            inbox_count += project_id is None
            missing_pdf_count += not has_pdf
            ready_to_read_count += has_pdf and status != "read"
    return {
        "project_count": project_count,
        "inbox_count": inbox_count,
        "missing_pdf_count": missing_pdf_count,
        "ready_to_read_count": ready_to_read_count,
    }


def _open_local(path, *, directory=False):
    exists = path.is_dir() if directory else path.is_file()
    if not exists:
        raise LibraryError("local_path_not_found", str(path))
    opener = getattr(os, "startfile", None)
    if opener is None:
        raise LibraryError("local_open_unavailable")
    opener(str(path))


def open_pdf(paper_id, *, base_dir=None):
    with _connection() as (conn, _):
        path = _paper(conn, paper_id)["pdf_path"]
    if not path:
        raise LibraryError("pdf_not_found", paper_id)
    _open_local(_managed_path(_root(base_dir), path))


def open_project_folder(project_id, *, base_dir=None):
    root = _root(base_dir)
    with _connection() as (conn, _):
        folder = _project(conn, project_id)["folder_name"]
    _open_local(_managed_path(root, root / folder), directory=True)
