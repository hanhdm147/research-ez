"""Contract scenarios of the Zotero sync tables (docs/zotero_import.md): one item in two
collections, citekey drift at two lifecycle stages + multi-database rename that keeps manual
effect labels, a supplement added after extraction, crash-safe rename resume, primary PDF swap.
Mock local API + temporary databases only.

Run from the project root:
    python -m pytest tests/test_zotero_contract.py -q
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import core.db as db  # noqa: E402
from core import effect_store  # noqa: E402
from core import zotero_sync as zs  # noqa: E402
from zotero_fixtures import Library, MockZoteroServer  # noqa: E402

NAMES = ["Adams", "Baker", "Clark", "Davis", "Evans", "Foster", "Green", "Hughes", "Irwin", "Jones",
         "Kelly", "Lewis", "Moore"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "research_gap.db"))
    db.init_db()
    e = {"tmp": tmp_path, "queue": str(tmp_path / "queue_state.db"), "papers": tmp_path / "papers",
         "effects": effect_store.default_store_path(str(tmp_path / "research_gap.db"))}
    e["schema"] = effect_store.schema_signature(db.DB_PATH)
    yield e
    assert effect_store.schema_signature(db.DB_PATH) == e["schema"]      # main DB schema never changes


def sync(env, srv, collection):
    with zs.zotero_source(srv.base_url) as (src, mode):
        return zs.sync_collection(src, mode, collection, papers_dir=env["papers"], queue_path=env["queue"])


def rows(env):
    return {r["zotero_item_key"]: r for r in zs.map_rows(env["queue"])}


def extract(citekey, n_rows=3):
    rels = [{"iv": f"Transparency {i}", "dv": "Trust", "page": 1, "quote": f"{citekey} body text",
             "functional_form": "positive"} for i in range(n_rows)]
    db.mark_extracted(citekey, json.dumps({"tested_relationships": rels}))
    conn = db.get_connection()
    conn.execute("UPDATE relationships SET approved = 1 WHERE citekey = ?", (citekey,))
    conn.commit()
    conn.close()


def test_one_item_in_two_collections(env):
    lib = Library(env["tmp"] / "zot")
    lib.collection("CA", "Collection A")
    lib.collection("CB", "Collection B")
    for n in range(13):
        cols = ["CA"] if n < 10 else ["CB"]
        if 7 <= n < 10:
            cols = ["CA", "CB"]                                  # 3 items in both collections
        lib.item(f"I{n:02d}", f"Paper {NAMES[n]} on trust", NAMES[n], 2020, doi=f"10.1000/i{n}",
                 collections=cols, pdfs=[(f"i{n}.pdf", f"I{n} body", "storage")])
    with MockZoteroServer(lib) as srv:
        ra = sync(env, srv, "CA")
        rb = sync(env, srv, "CB")
    assert ra["items_scanned"] == 10 and rb["items_scanned"] == 6
    m = rows(env)
    assert len(m) == 13 and len(db.existing_citekeys()) == 13              # not 16
    both = [k for k, r in m.items() if sorted(json.loads(r["active_collection_keys_json"])) == ["CA", "CB"]]
    assert sorted(both) == ["I07", "I08", "I09"]
    assert len({r["app_citekey"] for r in m.values()}) == 13
    # removing an item from ONE collection keeps it ACTIVE through the other
    lib.items["I08"]["collections"] = ["CB"]
    with MockZoteroServer(lib) as srv:
        sync(env, srv, "CA")
    r = rows(env)["I08"]
    assert json.loads(r["active_collection_keys_json"]) == ["CB"] and r["membership_status"] == "ACTIVE"
    assert r["app_citekey"] not in zs.collection_citekeys("CA", env["queue"])


def test_citekey_drift_and_rename_everywhere(env):
    lib = Library(env["tmp"] / "zot")
    lib.collection("C", "C")
    lib.item("ING", "Ingested only", "Adams", 2024, doi="10.1000/ing", citekey="adams2024", collections=["C"],
             pdfs=[("ing.pdf", "ING body", "storage")])
    lib.item("REV", "Reviewed paper", "Baker", 2025, doi="10.1000/rev", citekey="baker2025pre", collections=["C"],
             pdfs=[("rev.pdf", "REV body", "storage")])
    with MockZoteroServer(lib) as srv:
        sync(env, srv, "C")
        extract("baker2025pre")
        effect_store.sync_from_db(store_path=env["effects"])
        rel_ids = [r["id"] for r in effect_store.read_relationships(citekeys=["baker2025pre"])]
        assert effect_store.set_override("INDIRECT", relation_id=rel_ids[0], mediator="Understanding",
                                         note="checked", store_path=env["effects"])
        assert effect_store.set_override("DIRECT", relation_id=rel_ids[1], store_path=env["effects"])
        old_fps = {l["relation_id"]: l["relation_fingerprint"] for l in effect_store.labels(env["effects"])}
        # BBT regenerates both keys (e.g. preprint -> published version)
        lib.items["ING"]["citekey"] = "adams2024final"
        lib.items["REV"]["citekey"] = "baker2026"
        res = sync(env, srv, "C")
    assert res["auto_renamed"] == [("ING", "adams2024", "adams2024final")]
    assert res["citekey_drift"] == [("REV", "baker2025pre", "baker2026")]
    assert res["status"] == "PARTIAL_WITH_CONFLICTS" and res["items_pending_decision"] == 1
    m = rows(env)
    assert m["ING"]["app_citekey"] == "adams2024final" and m["ING"]["citekey_status"] == "SYNCED"
    assert db.get_paper("adams2024final") and not db.get_paper("adams2024")
    assert db.paper_counts("adams2024final")["pages"] == 2
    assert m["REV"]["citekey_status"] == "DRIFT_NEEDS_DECISION"
    assert m["REV"]["pending_zotero_citekey"] == "baker2026" and m["REV"]["app_citekey"] == "baker2025pre"
    assert db.get_paper("baker2025pre")                                    # not renamed by the sync
    # user picks "rename everywhere"
    out = zs.rename_citekey_everywhere("REV", env["papers"], queue_path=env["queue"], effects_path=env["effects"])
    assert out["relationships"] == 3 and out["manual_kept"] == 2
    labels = effect_store.labels(env["effects"])
    manual = [l for l in labels if l["is_manual_override"]]
    assert len(manual) == 2 and all(l["citekey"] == "baker2026" for l in manual)
    assert {l["effect_type"] for l in manual} == {"INDIRECT", "DIRECT"}
    assert next(l for l in manual if l["effect_type"] == "INDIRECT")["override_note"] == "checked"
    assert all(l["relation_fingerprint"] != old_fps[l["relation_id"]] for l in manual)   # new fingerprints
    assert all(fp == l["relation_fingerprint"] for l, fp in zip(
        sorted(labels, key=lambda x: x["row_no"]),
        effect_store.fingerprints(effect_store.read_relationships(citekeys=["baker2026"]))))
    conn = db.get_connection()
    assert conn.execute("SELECT COUNT(*), SUM(approved) FROM relationships WHERE citekey = 'baker2026'"
                        ).fetchone() == (3, 3)
    conn.close()
    r = rows(env)["REV"]
    assert (r["app_citekey"], r["citekey_status"], r["pending_zotero_citekey"]) == ("baker2026", "SYNCED", None)
    assert zs.renamed_citekeys(env["queue"]) == {"baker2025pre": "baker2026"}
    assert (env["papers"] / "baker2026.pdf").exists()


def test_keep_local_citekey_is_sticky(env):
    lib = Library(env["tmp"] / "zot")
    lib.collection("C", "C")
    lib.item("REV", "Reviewed", "Baker", 2025, doi="10.1000/rev", citekey="baker2025", collections=["C"],
             pdfs=[("rev.pdf", "REV", "storage")])
    with MockZoteroServer(lib) as srv:
        sync(env, srv, "C")
        extract("baker2025")
        lib.items["REV"]["citekey"] = "baker2025x"
        sync(env, srv, "C")
        zs.keep_local_citekey("REV", env["queue"])
        lib.items["REV"]["citekey"] = "baker2025y"
        lib.items["REV"]["title"] = "Reviewed (published version)"
        lib.bump("REV")
        res = sync(env, srv, "C")
    r = rows(env)["REV"]
    assert r["citekey_status"] == "PINNED_LOCAL" and r["app_citekey"] == "baker2025"
    assert res["citekey_drift"] == [] and res["status"] == "COMPLETED"
    assert db.get_paper("baker2025")["title"] == "Reviewed (published version)"   # metadata still syncs


def test_rename_resumes_after_crash(env):
    lib = Library(env["tmp"] / "zot")
    lib.collection("C", "C")
    lib.item("REV", "Reviewed", "Baker", 2025, doi="10.1000/rev", citekey="baker2025", collections=["C"],
             pdfs=[("rev.pdf", "REV", "storage")])
    with MockZoteroServer(lib) as srv:
        sync(env, srv, "C")
    extract("baker2025")
    effect_store.sync_from_db(store_path=env["effects"])
    rid = effect_store.read_relationships(citekeys=["baker2025"])[0]["id"]
    effect_store.set_override("TOTAL", relation_id=rid, store_path=env["effects"])
    # crash right after step 2: intent written, main DB renamed, sidecars not yet
    conn = zs.connect_queue(env["queue"])
    sid = conn.execute("SELECT sync_map_id FROM zotero_sync_map").fetchone()[0]
    with conn:
        conn.execute("INSERT INTO citekey_renames VALUES ('i1', ?, 'baker2025', 'baker_new', 2, 'OPEN', 'now', NULL)",
                     (sid,))
    conn.close()
    db.rename_paper("baker2025", "baker_new", env["papers"])
    done = zs.resume_open_renames(env["papers"], env["queue"], env["effects"])
    assert len(done) == 1 and done[0]["manual_kept"] == 1
    assert rows(env)["REV"]["app_citekey"] == "baker_new"
    manual = [l for l in effect_store.labels(env["effects"]) if l["is_manual_override"]]
    assert manual[0]["citekey"] == "baker_new" and manual[0]["effect_type"] == "TOTAL"
    assert zs.resume_open_renames(env["papers"], env["queue"], env["effects"]) == []   # nothing left


def test_supplement_added_after_extraction(env):
    lib = Library(env["tmp"] / "zot")
    lib.collection("C", "C")
    lib.item("S", "Paper with late appendix", "Clark", 2023, doi="10.1000/s", citekey="clark2023",
             collections=["C"], pdfs=[("clark.pdf", "S body", "storage")])
    with MockZoteroServer(lib) as srv:
        sync(env, srv, "C")
        extract("clark2023")
        before = db.get_paper("clark2023")
        conn = db.get_connection()
        body_pages = conn.execute("SELECT page_number, text FROM pages WHERE citekey = 'clark2023'").fetchall()
        conn.close()
        lib.attach("S", "SAPP", "Online_Appendix_Robustness.pdf", "S appendix")
        res = sync(env, srv, "C")
    assert res["supplement_added"] == [("S", "clark2023")]
    r = rows(env)["S"]
    assert r["pdf_sync_flag"] == "SUPPLEMENT_ADDED" and r["primary_attachment_key"] == "SP1"
    supp = json.loads(r["supplement_attachments_json"])
    assert [(s["attachment_key"], s["extracted_flag"], s["role_source"]) for s in supp] == \
        [("SAPP", False, "AUTO_FILENAME_RULE")]
    after = db.get_paper("clark2023")
    assert after["extracted_at"] == before["extracted_at"] and after["sha256"] == before["sha256"]
    conn = db.get_connection()
    assert conn.execute("SELECT page_number, text FROM pages WHERE citekey = 'clark2023'").fetchall() == body_pages
    conn.close()
    pend = zs.pending_supplements(env["queue"])
    assert [(p["citekey"], [s["attachment_key"] for s in p["supplements"]]) for p in pend] == [("clark2023", ["SAPP"])]
    zs.mark_supplement_extracted("S", "SAPP", env["queue"])
    assert rows(env)["S"]["pdf_sync_flag"] == "OK" and zs.pending_supplements(env["queue"]) == []
    with MockZoteroServer(lib) as srv:
        sync(env, srv, "C")
    assert rows(env)["S"]["pdf_sync_flag"] == "OK"                         # stays extracted
    assert zs.combined_file_sha256(r["primary_pdf_sha256"], supp) != zs.combined_file_sha256(r["primary_pdf_sha256"], [])


def test_ambiguous_primary_and_swap(env):
    lib = Library(env["tmp"] / "zot")
    lib.collection("C", "C")
    lib.item("AMB", "Two candidate PDFs", "Davis", 2022, doi="10.1000/amb", citekey="davis2022",
             collections=["C"], pdfs=[("Version A.pdf", "AMB a", "storage"), ("Version B.pdf", "AMB b", "storage")])
    with MockZoteroServer(lib) as srv:
        res = sync(env, srv, "C")
        r = rows(env)["AMB"]
        assert r["pdf_sync_flag"] == "AMBIGUOUS_PRIMARY" and res["items_pending_decision"] == 1
        other = json.loads(r["supplement_attachments_json"])[0]["attachment_key"]
        zs.swap_primary("AMB", other, env["queue"])
        res = sync(env, srv, "C")
    r = rows(env)["AMB"]
    assert r["primary_attachment_key"] == other and r["pdf_sync_flag"] != "AMBIGUOUS_PRIMARY"
    supp = json.loads(r["supplement_attachments_json"])
    assert supp[0]["role_source"] == "MANUAL_USER_SWAP" and supp[0]["is_manual_override"] is True
