"""Zotero import: readers, 3-tier dedup, incremental sync, offline fallback. No real Zotero, no
internet: a mock local API on 127.0.0.1 and a small fake zotero.sqlite (tests/zotero_fixtures.py),
a temporary main database and a temporary queue_state.db.

Run from the project root:
    python -m pytest tests/test_zotero_sync.py -q
"""

import hashlib
import os
import sqlite3
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import core.db as db  # noqa: E402
from core import effect_store  # noqa: E402
from core import zotero_sync as zs  # noqa: E402
from core.zotero_dedup import PaperIndex  # noqa: E402
from core.zotero_local_api import FORBIDDEN, OFFLINE, READY_BBT, READY_NO_BBT, ZoteroLocalClient  # noqa: E402
from core.zotero_models import (ZoteroAttachment, ZoteroItem, collection_tree, file_url_to_path,  # noqa: E402
                                normalize_doi)
from core.zotero_snapshot import ZoteroSnapshot  # noqa: E402
from zotero_fixtures import Library, MockZoteroServer, build_sqlite, free_port_url, make_pdf  # noqa: E402

FUZZY_OLD = "Algorithm aversion: people erroneously avoid algorithms after seeing them err"
FUZZY_NEW = "Algorithm Aversion - People Erroneously Avoid Algorithms after Seeing Them Err."


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Temporary main DB + queue DB + papers folder."""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "research_gap.db"))
    db.init_db()
    return {"tmp": tmp_path, "queue": str(tmp_path / "queue_state.db"), "papers": tmp_path / "papers"}


def add_main_paper(citekey, doi="", title="", author="", year=None, pdf_text=None, tmp=None):
    """A paper uploaded by hand before Zotero was connected (same steps as ui/classic_tools.py)."""
    from core.ingest import ingest_pdf
    pdf = make_pdf(tmp / "manual" / f"{citekey}_upload.pdf", pdf_text or f"manual {citekey}")
    ingest_pdf(str(pdf), citekey)
    db.save_paper_meta(citekey, author, year, title, doi, sha(pdf), "manual")
    return pdf


def standard_library(tmp) -> Library:
    """Collection COLA (+ sub-collection COLB): 15 academic items, 1 note, 1 web page."""
    lib = Library(tmp / "zot")
    lib.collection("COLA", "Algorithm aversion")
    lib.collection("COLB", "Sub topic", parent="COLA")
    lib.item("A01", "Trust in automated advice", "Dietvorst", 2015, doi="10.1037/XGE0000033",
             citekey="dietvorst2015trust", pdfs=[("Dietvorst 2015.pdf", "A01 body", "storage")])
    lib.item("A02", "Hand uploaded paper without DOI", "Logg", 2019, citekey="logg2019",
             pdfs=[("logg.pdf", "A02 body", "storage")])
    lib.item("A03", FUZZY_NEW, "Dietvorst", 2016, pdfs=[("aversion.pdf", "A03 body", "storage")])
    lib.item("A04", "Paper with an online appendix", "Burton", 2020, doi="10.1000/a04",
             pdfs=[("Burton 2020.pdf", "A04 main", "storage"), ("Online_Appendix.pdf", "A04 app", "storage")])
    lib.item("A05", "Metadata only, no PDF yet", "Castelo", 2019, doi="10.1000/a05", citekey="castelo2019")
    lib.item("A06", "Linked file in a Vietnamese folder", "Nguyễn", 2021, doi="10.1000/a06",
             pdfs=[("Bài báo 1.pdf", "A06 body", "linked:Tài liệu đọc/Bài báo 1.pdf")])
    lib.item("A07", "Item in the sub-collection", "Jussupow", 2020, doi="10.1000/a07", collections=["COLB"],
             citekey="jussupow2020")
    lib.attach("A07", "A07P1", "jussupow.pdf", "A07 body")
    for n in range(8, 16):
        lib.item(f"A{n:02d}", f"Plain paper number {n} about human algorithm collaboration", f"Author{n}",
                 2010 + n, doi=f"10.1000/a{n:02d}", citekey=f"author{n}{2010 + n}",
                 pdfs=[(f"paper{n}.pdf", f"A{n:02d} body", "storage")])
    lib.item("N01", "A loose note", item_type="note")
    lib.item("W01", "A blog post", item_type="webpage")
    return lib


def preload_four(env, lib):
    t = env["tmp"]
    add_main_paper("Dietvorst_2015", doi="https://doi.org/10.1037/xge0000033", title="Trust in automated advice",
                   author="Dietvorst", year=2015, tmp=t)                                    # tier 1 DOI
    a02 = lib.items["A02"]["attachments"][0]["path"]
    from core.ingest import ingest_pdf
    ingest_pdf(a02, "Logg_2019")                                                             # tier 2 hash
    db.save_paper_meta("Logg_2019", "Logg", 2019, "Some other title typed by hand", "", sha(a02), "manual")
    add_main_paper("Dietvorst_2016", title=FUZZY_OLD, author="Dietvorst", year=2016, tmp=t)  # tier 3 fuzzy
    add_main_paper("Other_2001", doi="10.9999/unrelated", title="Completely different", author="Other",
                   year=2001, tmp=t)                                                         # no match


# ------------------------------------------------------------------ unit helpers
def test_file_url_to_windows_path():
    assert file_url_to_path("file:///C:/Users/H%C3%A2n/My%20Papers/B%C3%A0i%20b%C3%A1o.pdf") == \
        "C:\\Users\\Hân\\My Papers\\Bài báo.pdf"
    assert file_url_to_path("file:///D:/%E8%AB%96%E6%96%87/a%20b.pdf") == "D:\\論文\\a b.pdf"
    assert file_url_to_path("file://server/share/x.pdf") == "\\\\server\\share\\x.pdf"
    assert file_url_to_path("file:///home/u/a.pdf") == "/home/u/a.pdf"
    assert file_url_to_path("https://example.org/a.pdf") is None


def test_doi_and_citekey_helpers():
    assert normalize_doi(" https://doi.org/10.1037/XGE0000033 ") == "10.1037/xge0000033"
    assert normalize_doi("doi:10.1/AB C") == "10.1/abc"
    it = ZoteroItem("K", "journalArticle", extra="Citation Key: kim2023trust\nother")
    assert it.zotero_citekey == "kim2023trust" and it.citekey_source == "ZOTERO_EXTRA"
    it.citekey_bbt = "kim2023trust"
    assert it.citekey_source == "BBT_PINNED"
    it2 = ZoteroItem("K2", "journalArticle", citekey_bbt="lee2020")
    assert it2.citekey_source == "BBT_DYNAMIC"
    assert ZoteroItem("K3", "journalArticle").citekey_source == "APP_GENERATED"


def test_primary_and_supplement_rules(tmp_path):
    def att(key, name, tags=(), title=""):
        p = make_pdf(tmp_path / key / name, key)
        return ZoteroAttachment(key, name, "application/pdf", "imported_file", str(p), tags=list(tags), title=title)
    it = ZoteroItem("I", "journalArticle")
    it.attachments = [att("a", "Kim 2023.pdf"), att("b", "kim_2023_SI.pdf"), att("c", "Internet Appendix.pdf"),
                      att("d", "tables.pdf", tags=["supplement"]), att("e", "Robustness checks.pdf")]
    primary, supps, amb = it.split_pdfs()
    assert primary.key == "a" and not amb
    assert {s.key for s in supps} == {"b", "c", "d", "e"}
    assert it.attachments[3].supplement_source == "AUTO_ZOTERO_TAG"
    it.attachments = [att("p", "SSRN preprint.pdf"), att("q", "Published version.pdf")]
    primary, supps, amb = it.split_pdfs()
    assert primary.key == "q" and not amb                      # the draft loses the tie
    it.attachments = [att("x", "Version one.pdf"), att("y", "Version two.pdf")]
    os.utime(it.attachments[0].path, (1, 2_000_000_000))       # x is the newest file
    primary, supps, amb = it.split_pdfs()
    assert amb and primary.key == "x"


def test_collection_tree():
    from core.zotero_models import ZoteroCollection
    tree = collection_tree([ZoteroCollection("B", "beta", "A"), ZoteroCollection("A", "alpha"),
                            ZoteroCollection("C", "child of beta", "B")])
    assert [(d, c.key) for d, c in tree] == [(0, "A"), (1, "B"), (2, "C")]


def test_dedup_accuracy_on_fake_pairs():
    """Tier 1 and 2: 100% correct; tier 3: >= 95% correct on 20 near / not-near pairs."""
    existing = [{"citekey": "P1", "doi": "10.1/abc", "sha256": "h1", "title": "Trust and reliance on AI advice",
                 "first_author": "Kim", "year": 2020},
                {"citekey": "P2", "doi": "", "sha256": "h2", "title": "Explaining algorithmic decisions to users",
                 "first_author": "Lee", "year": 2021}]
    idx = PaperIndex(existing)
    assert idx.match(doi="HTTPS://DOI.ORG/10.1/ABC").tier == "TIER1_DOI"
    assert idx.match(pdf_sha256="h2").tier == "TIER2_PDF_HASH"
    assert idx.match(citekey="p1").tier == "TIER2_CITEKEY"
    assert idx.match(citekey="p1", doi="10.1/zzz").tier == "NEW"          # same key, different DOI
    positives = [("Trust and Reliance on AI Advice.", "Kim", 2020), ("Trust and reliance on A.I. advice", "Kim", 2020),
                 ("trust and reliance on ai advice ", "Kim", 2020), ("Trust & reliance on AI advice", "Kim", 2020),
                 ("Trust and reliance on <i>AI</i> advice", "Kim", 2020),
                 ("Explaining algorithmic decisions to users", "Lee", 2021),
                 ("Explaining Algorithmic Decisions to Users!", "Lee", 2021),
                 ("Explaining algorithmic decision to users", "Lee", 2021),
                 ("Explaining algorithmic decisions to the users", "Lee", 2021),
                 ("Explaining algorithmic decisions to users", "LEE", 2021)]
    negatives = [("Trust and reliance on AI advice", "Kim", 2019), ("Trust and reliance on AI advice", "Park", 2020),
                 ("Distrust of human advice", "Kim", 2020), ("Explaining algorithmic decisions to managers", "Lee", 2021),
                 ("Explaining algorithmic decisions", "Lee", 2022), ("Trust in robots", "Kim", 2020),
                 ("Explaining human decisions to users", "Lee", 2021), ("Reliance on AI advice in medicine", "Kim", 2020),
                 ("Trust and reliance on AI advice", "", 2020), ("Algorithm aversion", "Lee", 2021)]
    correct = sum(idx.match(title=t, first_author=a, year=y).tier == "TIER3_FUZZY" for t, a, y in positives)
    correct += sum(idx.match(title=t, first_author=a, year=y).tier == "NEW" for t, a, y in negatives)
    assert correct / 20 >= 0.95, correct


# ------------------------------------------------------------------ readers
def test_api_and_snapshot_read_the_same_items(tmp_path):
    lib = standard_library(tmp_path)
    build_sqlite(lib)
    with MockZoteroServer(lib) as srv:
        client = ZoteroLocalClient(srv.base_url)
        assert client.status() == READY_BBT
        api_items, api_skipped = client.collection_items("COLA", True)
        assert client.library_version == lib.version
    with ZoteroSnapshot(str(lib.data_dir), str(lib.linked_base)) as snap:
        snap_items, snap_skipped = snap.collection_items("COLA", True)
    assert len(api_items) == len(snap_items) == 15
    assert sorted(api_skipped) == sorted(snap_skipped) == ["N01", "W01"]

    def view(items):
        return {i.key: (i.title, i.first_author, i.year, i.doi_norm, i.zotero_citekey,
                        sorted((a.key, a.path) for a in i.pdfs)) for i in items}
    assert view(api_items) == view(snap_items)
    a06 = next(i for i in api_items if i.key == "A06")
    assert a06.pdfs[0].path.endswith(os.path.join("Tài liệu đọc", "Bài báo 1.pdf"))
    assert os.path.isfile(a06.pdfs[0].path)


def test_status_codes(tmp_path):
    lib = standard_library(tmp_path)
    with MockZoteroServer(lib, bbt=False) as srv:
        assert ZoteroLocalClient(srv.base_url).status() == READY_NO_BBT
        items, _ = ZoteroLocalClient(srv.base_url).collection_items("COLA")
        assert next(i for i in items if i.key == "A01").citekey_bbt == ""
    with MockZoteroServer(lib, forbidden=True) as srv:
        assert ZoteroLocalClient(srv.base_url).status() == FORBIDDEN
    assert ZoteroLocalClient(free_port_url(), timeout=1).status() == OFFLINE


def test_client_sends_only_reads(tmp_path):
    lib = standard_library(tmp_path)
    with MockZoteroServer(lib) as srv:
        ZoteroLocalClient(srv.base_url).collection_items("COLA")
    posts = [p for m, p in srv.requests if m != "GET"]
    assert posts and all(p == "/better-bibtex/json-rpc" for p in posts)   # only the read-only BBT lookup


# ------------------------------------------------------------------ first import + dedup
def test_first_import_with_dedup(env):
    lib = standard_library(env["tmp"])
    preload_four(env, lib)
    schema_before = effect_store.schema_signature(db.DB_PATH)
    with MockZoteroServer(lib) as srv:
        with zs.zotero_source(srv.base_url) as (src, mode):
            assert mode == zs.MODE_API_BBT
            plan = zs.plan_sync(src, mode, "COLA", True, env["queue"])
            assert len(plan.fuzzy) == 1 and plan.fuzzy[0].match.citekey == "Dietvorst_2016"
            res = zs.apply_sync(plan, {"A03": "merge"}, env["papers"], env["queue"])
    assert res["status"] == "COMPLETED", res
    tiers = {k: t for k, _, t in res["linked"]}
    assert tiers == {"A01": "TIER1_DOI", "A02": "TIER2_PDF_HASH", "A03": "TIER3_FUZZY_CONFIRMED"}
    assert len(res["imported"]) == 11 and len(res["no_pdf"]) == 1           # 12 new papers
    assert res["items_added"] == 11
    assert len(db.existing_citekeys()) == 4 + 11
    rows = {r["zotero_item_key"]: r for r in zs.map_rows(env["queue"])}
    assert len(rows) == 15
    # citekeys: BBT key when available, else Surname_Year; papers matched to old uploads keep their key
    assert rows["A07"]["app_citekey"] == "jussupow2020" and rows["A07"]["citekey_source"] == "BBT_DYNAMIC"
    assert rows["A04"]["app_citekey"] == "Burton_2020" and rows["A04"]["citekey_source"] == "APP_GENERATED"
    assert rows["A01"]["app_citekey"] == "Dietvorst_2015" and rows["A01"]["citekey_status"] == "PINNED_LOCAL"
    assert rows["A05"]["pdf_sync_flag"] == "NO_PDF_ATTACHED" and not db.get_paper("castelo2019")
    import json
    supp = json.loads(rows["A04"]["supplement_attachments_json"])
    assert [s["title"] for s in supp] == ["Online_Appendix.pdf"]
    assert set(supp[0]) == {"attachment_key", "path", "sha256", "title", "role_source", "is_manual_override",
                            "extracted_flag"}
    assert rows["A04"]["primary_attachment_key"] == "A04P1"
    # imported paper: pages + metadata like a manual upload, Zotero path kept as original_path
    p = db.get_paper("jussupow2020")
    assert p["doi"] == "10.1000/a07" and p["meta_source"] == "zotero" and p["year"] == 2020
    assert (env["papers"] / "jussupow2020.pdf").exists()
    assert db.paper_counts("jussupow2020")["pages"] == 2
    # empty DOI of the hand-uploaded hash match is filled, existing values are not overwritten
    assert db.get_paper("Logg_2019")["title"] == "Some other title typed by hand"
    assert effect_store.schema_signature(db.DB_PATH) == schema_before
    run = zs.runs(env["queue"])[-1]
    assert run["connector_mode"] == "LOCAL_API_BBT" and run["items_scanned"] == 15
    assert run["new_library_version"] == lib.version and run["since_library_version"] is None


def test_fuzzy_without_decision_waits(env):
    lib = standard_library(env["tmp"])
    preload_four(env, lib)
    with MockZoteroServer(lib) as srv:
        with zs.zotero_source(srv.base_url) as (src, mode):
            res = zs.sync_collection(src, mode, "COLA", papers_dir=env["papers"], queue_path=env["queue"])
            assert res["status"] == "PARTIAL_WITH_CONFLICTS" and res["fuzzy_pending"] == ["A03"]
            row = next(r for r in zs.map_rows(env["queue"]) if r["zotero_item_key"] == "A03")
            assert row["membership_status"] == "FUZZY_PENDING_CONFIRM" and row["app_citekey"] is None
            assert row["fuzzy_candidate_citekey"] == "Dietvorst_2016"
            res2 = zs.sync_collection(src, mode, "COLA", decisions={"A03": "new"}, papers_dir=env["papers"],
                                      queue_path=env["queue"])
    assert res2["status"] == "COMPLETED" and [k for k, _ in res2["imported"]] == ["A03"]
    assert zs.runs(env["queue"])[-1]["since_library_version"] == lib.version


# ------------------------------------------------------------------ incremental sync
def _extract(citekey, n_rows=2):
    """Pretend the AI extracted the paper and the user approved every row."""
    import json
    rels = [{"iv": f"IV{i}", "dv": f"DV{i}", "page": 1, "quote": f"{citekey} body", "functional_form": "positive"}
            for i in range(n_rows)]
    db.mark_extracted(citekey, json.dumps({"tested_relationships": rels}))
    conn = db.get_connection()
    conn.execute("UPDATE relationships SET approved = 1 WHERE citekey = ?", (citekey,))
    conn.commit()
    conn.close()


def _rel_counts():
    conn = db.get_connection()
    try:
        return conn.execute("SELECT COUNT(*), SUM(approved) FROM relationships").fetchone()
    finally:
        conn.close()


def test_sync_delta(env):
    lib = standard_library(env["tmp"])
    with MockZoteroServer(lib) as srv:
        with zs.zotero_source(srv.base_url) as (src, mode):
            zs.sync_collection(src, mode, "COLA", papers_dir=env["papers"], queue_path=env["queue"])
        rows = {r["zotero_item_key"]: r for r in zs.map_rows(env["queue"])}
        removed_ck, pdf_ck = rows["A08"]["app_citekey"], rows["A09"]["app_citekey"]
        _extract(removed_ck)
        _extract(pdf_ck)
        before = _rel_counts()
        schema_before = effect_store.schema_signature(db.DB_PATH)
        # Zotero changes: +2 items, -1 item with approved rows, DOI edit, new PDF for an extracted paper,
        # first PDF for the metadata-only item
        lib.item("A16", "New paper sixteen", "New", 2024, doi="10.1000/a16",
                 pdfs=[("p16.pdf", "A16 body", "storage")])
        lib.item("A17", "New paper seventeen", "New", 2025, doi="10.1000/a17",
                 pdfs=[("p17.pdf", "A17 body", "storage")])
        lib.items["A08"]["collections"] = []
        lib.items["A10"]["DOI"] = "10.1000/A10-CORRECTED"
        lib.bump("A10")
        lib.items["A09"]["attachments"] = []
        lib.attach("A09", "A09P2", "published.pdf", "A09 published version")
        lib.attach("A05", "A05P1", "castelo.pdf", "A05 body")
        with zs.zotero_source(srv.base_url) as (src, mode):
            res = zs.sync_collection(src, mode, "COLA", papers_dir=env["papers"], queue_path=env["queue"])
    assert res["status"] == "COMPLETED", res
    assert _rel_counts() == before                                    # 0 relationships lost
    assert effect_store.schema_signature(db.DB_PATH) == schema_before
    rows = {r["zotero_item_key"]: r for r in zs.map_rows(env["queue"])}
    assert rows["A08"]["membership_status"] == "UNLINKED_FROM_COLLECTION"
    assert rows["A08"]["active_collection_keys_json"] == "[]"
    assert db.get_paper(removed_ck) is not None                       # never deleted
    assert rows["A09"]["pdf_sync_flag"] == "PRIMARY_PDF_CHANGED"
    assert rows["A09"]["primary_attachment_key"] == "A09P2"
    assert db.get_paper(pdf_ck)["extracted_at"]                       # old extraction kept
    assert db.get_paper(rows["A10"]["app_citekey"])["doi"] == "10.1000/a10-corrected"
    assert {k for k, _ in res["imported"]} == {"A16", "A17", "A05"}
    assert db.paper_counts("castelo2019")["pages"] == 2 and rows["A05"]["pdf_sync_flag"] == "OK"
    assert res["items_added"] == 3 and res["items_unlinked"] == 1
    assert zs.collection_citekeys("COLA", env["queue"]).count(removed_ck) == 0
    # the flag stays until the user acts
    with MockZoteroServer(lib) as srv:
        with zs.zotero_source(srv.base_url) as (src, mode):
            zs.sync_collection(src, mode, "COLA", papers_dir=env["papers"], queue_path=env["queue"])
    assert next(r for r in zs.map_rows(env["queue"]) if r["zotero_item_key"] == "A09")["pdf_sync_flag"] == \
        "PRIMARY_PDF_CHANGED"
    zs.clear_pdf_flag("A09", env["queue"])


def test_trashed_item_is_marked_not_deleted(env):
    lib = standard_library(env["tmp"])
    with MockZoteroServer(lib) as srv:
        with zs.zotero_source(srv.base_url) as (src, mode):
            zs.sync_collection(src, mode, "COLA", papers_dir=env["papers"], queue_path=env["queue"])
            lib.items["A11"]["trashed"] = True
            zs.sync_collection(src, mode, "COLA", papers_dir=env["papers"], queue_path=env["queue"])
    row = next(r for r in zs.map_rows(env["queue"]) if r["zotero_item_key"] == "A11")
    assert row["membership_status"] == "ZOTERO_TRASHED" and db.get_paper(row["app_citekey"])


def test_unchanged_resync_changes_nothing(env):
    lib = standard_library(env["tmp"])
    with MockZoteroServer(lib) as srv:
        with zs.zotero_source(srv.base_url) as (src, mode):
            zs.sync_collection(src, mode, "COLA", papers_dir=env["papers"], queue_path=env["queue"])
            res = zs.sync_collection(src, mode, "COLA", papers_dir=env["papers"], queue_path=env["queue"])
    assert (res["items_added"], res["items_updated"], res["items_unlinked"]) == (0, 0, 0)


# ------------------------------------------------------------------ offline fallback
def _fingerprint_files(lib):
    files = [lib.data_dir / n for n in ("zotero.sqlite", "zotero.sqlite-wal", "zotero.sqlite-shm",
                                        "better-bibtex.sqlite")]
    return {f.name: (sha(f), f.stat().st_mtime_ns) for f in files if f.exists()}


def test_fallback_to_snapshot_leaves_zotero_files_untouched(env):
    lib = standard_library(env["tmp"])
    build_sqlite(lib)
    before = _fingerprint_files(lib)
    with zs.zotero_source(free_port_url(), data_dir=str(lib.data_dir), linked_base_dir=str(lib.linked_base),
                          timeout=1) as (src, mode):
        assert mode == zs.MODE_SNAPSHOT
        res = zs.sync_collection(src, mode, "COLA", papers_dir=env["papers"], queue_path=env["queue"])
    assert res["status"] == "COMPLETED" and len(res["imported"]) == 14
    assert _fingerprint_files(lib) == before                       # SHA-256 and mtime unchanged
    assert zs.runs(env["queue"])[-1]["connector_mode"] == "SQLITE_SHADOW_COPY"
    assert db.get_paper("dietvorst2015trust")["doi"] == "10.1037/xge0000033"


def test_snapshot_reads_uncheckpointed_wal(env):
    lib = standard_library(env["tmp"])
    build_sqlite(lib, wal_extra=("W99", "Only in the WAL file"))
    try:
        assert (lib.data_dir / "zotero.sqlite-wal").stat().st_size > 0
        before = _fingerprint_files(lib)
        with ZoteroSnapshot(str(lib.data_dir), str(lib.linked_base)) as snap:
            items, _ = snap.collection_items("COLA", False)
        assert "W99" in {i.key for i in items}
        assert _fingerprint_files(lib) == before
    finally:
        lib.wal_conn.close()


def test_forbidden_needs_explicit_switch(env):
    lib = standard_library(env["tmp"])
    build_sqlite(lib)
    with MockZoteroServer(lib, forbidden=True) as srv:
        with pytest.raises(zs.ZoteroUnavailable) as e:
            with zs.zotero_source(srv.base_url, data_dir=str(lib.data_dir)):
                pass
        assert e.value.code == "zotero_forbidden"
        with zs.zotero_source(srv.base_url, data_dir=str(lib.data_dir), snapshot_when_forbidden=True) as (_, mode):
            assert mode == zs.MODE_SNAPSHOT
    with pytest.raises(zs.ZoteroUnavailable) as e:
        with zs.zotero_source(free_port_url(), data_dir=str(env["tmp"] / "nowhere"), timeout=1):
            pass
    assert e.value.code == "zotero_no_data_dir"


def test_missing_linked_files_do_not_crash(env):
    lib = Library(env["tmp"] / "zot")
    lib.collection("COLA", "A")
    lib.item("M01", "Linked file gone", "Wang", 2022, doi="10.1000/m01",
             pdfs=[("論文 草稿.pdf", "M01", "linked:研究 資料/論文 草稿.pdf")])
    lib.item("M02", "Storage file gone", "Wu", 2022, doi="10.1000/m02", pdfs=[("x.pdf", "M02", "missing")])
    lib.item("M03", "Fine", "Lin", 2022, doi="10.1000/m03", pdfs=[("ok.pdf", "M03", "storage")])
    Path(lib.items["M01"]["attachments"][0]["path"]).unlink()
    build_sqlite(lib)
    for prefer in ("api", "snapshot"):
        with MockZoteroServer(lib) as srv:
            with zs.zotero_source(srv.base_url, data_dir=str(lib.data_dir), linked_base_dir=str(lib.linked_base),
                                  prefer=prefer) as (src, mode):
                plan = zs.plan_sync(src, mode, "COLA", True, env["queue"] + prefer)
        assert {p.item.key: p.action for p in plan.items} == \
            {"M01": "file_missing", "M02": "file_missing", "M03": "import"}, prefer
    with ZoteroSnapshot(str(lib.data_dir)) as snap:                    # base dir not configured
        items, _ = snap.collection_items("COLA")
    assert next(i for i in items if i.key == "M01").attachments[0].problem == "LINKED_BASE_DIR_MISSING"


# ------------------------------------------------------------------ speed
def test_100_items_under_5_seconds(env):
    lib = Library(env["tmp"] / "zot")
    lib.collection("BIG", "Big collection")
    for n in range(100):
        lib.item(f"B{n:03d}", f"Generated paper {n} on topic {n % 7}", "Writer" + chr(97 + n % 26) + chr(97 + n // 26), 1990 + n % 30,
                 doi=f"10.5555/b{n}", citekey=f"writer{n}", collections=["BIG"],
                 pdfs=[(f"b{n}.pdf", f"B{n} body", "storage")])
    with MockZoteroServer(lib) as srv:
        t0 = time.perf_counter()
        with zs.zotero_source(srv.base_url) as (src, mode):
            res = zs.sync_collection(src, mode, "BIG", papers_dir=env["papers"], queue_path=env["queue"])
        elapsed = time.perf_counter() - t0
    assert res["items_added"] == 100
    assert elapsed < 5.0, elapsed
    print(f"100 items imported + dedup-checked in {elapsed:.2f} s")
