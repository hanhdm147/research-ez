"""Tests of the pending-features batch (2026-12-04, spec docs/specs/pending-features.md, section 5).

No network: fake OpenAlex client, fake Zotero readers, fake HTTP session for the Zotero Web API.
  1-2  PRISMA 2020 diagram from the Scout log (FB-71): counts add up, broken counts -> no diagram, AppTest + packet
  3    reading progress (FB-64), sidebar line in 3 languages (streak kept in the data, not shown since 05/12)
  Design review 05/12: compact PRISMA + database-only variant, Expand / meeting / Zotero dialogs, Screen 1 drawers
  (hidden "Check new" for a first-time user), dialog closed on page change
  4    Markdown / Obsidian zip (FB-65)
  5    advisor meeting .ics (FB-67)
  6    new papers since a saved search (FB-66)
  7    Zotero import into the shortlist (FB-72)
  8    Zotero push (FB-68)
  9    SQLite WAL (FB-47)
  10   privacy caption in Settings (FB-48)
  11   CITATION.cff (FB-25)
"""

import io
import json
import zipfile
from datetime import date, datetime, timedelta

import pytest
import yaml

import core.db as db
from core import framing, scout_prisma, scout_search as ss, scout_store as store, screening
from core import journal_tiers as jt
from tests.test_scout import ROOT, WORKS, FakeClient, _all_text, _app, _fill_shortlist, _goto
from ui.v2.i18n import EN, LANG_NAMES, MISSING, V2_TEXT

MARK = MISSING.split("{")[0]


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "pending.db"))
    monkeypatch.setattr(jt, "SJR_DIR", tmp_path / "sjr")
    monkeypatch.setattr(ss, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    db.init_db()
    return tmp_path


def _snow_run():
    store.start_run("R2", "t2", "algorithm aversion", 2015, 2026, 2)
    store.update_run("R2", status="done", n_returned=20, n_unique=15, n_after_tier=9, n_shown=8, n_kept=1,
                     n_snow_found=40, n_snow_shown=6, n_snow_kept=1)
    rows = [dict(ss.to_row(WORKS[1]), origin="search", tier_tier=1),
            dict(ss.to_row(WORKS[3]), origin="snowball", tier_tier=3)]
    store.save_kept("R2", rows, {"W2": {}, "W4": {}})


# ------------------------------------------------------------------ 1-2 PRISMA
def test_prisma_counts_add_up_and_draw(tmp_db):
    _fill_shortlist()
    _snow_run()
    store.save_kept("zotero", [{"openalex_id": "zotero:ABC", "origin": "zotero", "title": "From Zotero", "year": 2020}],
                    {"zotero:ABC": {}})
    c = scout_prisma.counts_from_log()
    assert screening.check_counts(c) == []
    d, o = c["databases"], c["other"]
    assert d["identified"] == 30 and d["removed_duplicates"] == 7 and d["screened"] == 13 and d["sought"] == 3
    assert o["identified"] == 41 and o["by_source"] == {"citation_searching": 40, "zotero": 1} and o["sought"] == 2
    assert c["included"]["reports"] == 0          # W1 has read_at but no PDF (citekey) -> not assessed
    store.set_item("W1", citekey="Smith_2016")
    c = scout_prisma.counts_from_log()
    assert screening.check_counts(c) == [] and c["included"]["studies"] == 1
    svg = scout_prisma.diagram()
    assert svg.startswith("<svg") and "(n = 30)" in svg and "Zotero" in svg


def test_prisma_broken_counts_give_no_diagram(tmp_db):
    c = scout_prisma.counts_from_log({"runs": []}, [])
    c["databases"]["identified"] = 5            # does not add up
    assert scout_prisma.diagram(counts=c) is None
    # a run with impossible numbers (kept > shown) is clamped, so the diagram still adds up
    log = {"runs": [{"n_returned": 3, "n_unique": 5, "n_shown": 9, "n_kept": 12}]}
    assert screening.check_counts(scout_prisma.counts_from_log(log, [])) == []


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_litreview_prisma_and_more_exports_render(tmp_db, lang):
    _fill_shortlist()
    store.set_item("W1", citekey="Smith_2016")
    at = _app()
    at.session_state["v2_lang"] = lang
    _goto(at, "litreview")
    assert not at.exception, [e.value for e in at.exception]
    assert MARK not in _all_text(at)
    keys = {b.key for b in at.get("download_button")}
    # design review 05/12: file downloads together (.bib + Markdown in "Other files"), forms in dialogs
    assert {"pf_prisma_dl", "pf_md_dl", "lr_dl_bib", "lr_dl_xlsx", "lr_dl_packet"} <= keys
    assert "pf_ics_dl" not in keys and V2_TEXT[lang]["pf_zp_no_key"] not in _all_text(at)
    buttons = {b.key for b in at.button}
    assert {"pf_prisma_expand", "pf_ics_btn", "pf_zp_btn"} <= buttons
    at.button(key="pf_ics_btn").click().run()                  # meeting dialog
    assert not at.exception, [e.value for e in at.exception]
    assert "pf_ics_dl" in {b.key for b in at.get("download_button")}
    at.button(key="pf_zp_btn").click().run()                   # Zotero dialog replaces it
    assert V2_TEXT[lang]["pf_zp_no_key"] in _all_text(at)
    assert "pf_ics_dl" not in {b.key for b in at.get("download_button")}
    at.button(key="pf_prisma_expand").click().run()            # large PRISMA dialog
    assert not at.exception and at.session_state["pf_dialog"] == "prisma"
    assert MARK not in _all_text(at)


def test_dialog_closes_on_page_change(tmp_db):
    _fill_shortlist()
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "litreview")
    at.button(key="pf_ics_btn").click().run()
    assert at.session_state["pf_dialog"] == "ics"
    _goto(at, "scout")
    assert "pf_dialog" not in at.session_state
    _goto(at, "litreview")
    assert "pf_ics_dl" not in {b.key for b in at.get("download_button")}


def test_prisma_compact_and_database_only(tmp_db):
    _fill_shortlist()
    _snow_run()
    full, small = scout_prisma.diagram(), scout_prisma.diagram(compact=True)
    width = lambda svg: float(svg.split('width="')[1].split('"')[0])   # noqa: E731
    assert width(small) < 1000 < width(full)
    assert "Registers (n = 0)" in full and "Registers (n = 0)" not in small     # zero lines left out on screen
    assert "(n = 40)" in small                                                 # same counts
    # no "other methods" records: the database-only variant (one column, no grey header)
    c = scout_prisma.counts_from_log({"runs": [{"n_returned": 9, "n_unique": 8, "n_shown": 5, "n_kept": 2}]}, [])
    one = scout_prisma.diagram(counts=c, compact=True)
    assert screening.LABELS["col_other"] not in one and width(one) < width(small)


def test_advisor_packet_has_prisma(tmp_db):
    _fill_shortlist()
    from ui.v2 import pending_ui
    html = framing.advisor_packet(topic="x", prisma_svg=pending_ui.prisma_svg())
    assert "<svg" in html and "PRISMA 2020" in html


# ------------------------------------------------------------------ 3 reading streak
def test_streak_rules():
    today = date(2026, 12, 10)
    days = [(today - timedelta(days=i)).isoformat() for i in (0, 1, 2)]
    assert store.streak_days(days, today) == 3
    assert store.streak_days(days[1:], today) == 2            # nothing yet today: yesterday's streak holds
    assert store.streak_days([days[0], days[2]], today) == 1  # a gap day resets it
    assert store.streak_days([], today) == 0


def test_read_log_and_sidebar(tmp_db):
    at = _app()
    at.session_state["v2_lang"] = EN
    at.run()
    assert "read" not in " ".join(c.value for c in at.sidebar.caption)   # empty shortlist: no line
    _fill_shortlist()
    store.set_item("W1", read_status="read")
    store.set_item("W3", read_status="skimmed")
    store.log_read("W3", "skimmed", date.today() - timedelta(days=1))
    p = store.reading_progress()
    assert p == {"n_total": 2, "n_read": 1, "n_skimmed": 1, "n_ai": 1, "streak_days": 2}
    for lang in LANG_NAMES:
        at = _app()
        at.session_state["v2_lang"] = lang
        at.run()
        side = " ".join(c.value for c in at.sidebar.caption)
        # design review 05/12: "x/N read" + the AI count (= the "Read by AI" card), no streak shown
        assert V2_TEXT[lang]["pf_read_line"].format(read=1, total=2, ai=1) in side
        assert "🔥" not in side and len(at.sidebar.get("progress")) == 1
        assert V2_TEXT[lang]["lr_log_n_read"] == V2_TEXT[lang]["kpi_read"]


# ------------------------------------------------------------------ 4 Markdown zip
def test_markdown_zip(tmp_db):
    _fill_shortlist()
    store.set_item("W1", citekey='Smith:2016/"x"')            # unsafe characters for a file name
    refs = [g["ref"] for g in framing.gap_leads()]
    store.save_card({"title": "Students", "quotes": refs, "rq_scope": "my RQ"})
    z = zipfile.ZipFile(io.BytesIO(framing.to_markdown_zip()))
    names = z.namelist()
    assert "Research EZ/Smith2016x.md" in names and "Research EZ/Gap cards.md" in names and "Research EZ/Index.md" in names
    assert len([n for n in names if n.endswith(".md")]) == 4
    note = z.read("Research EZ/Smith2016x.md").decode("utf-8")
    front = yaml.safe_load(note.split("---")[1])
    assert front["year"] == "2016" and front["key_paper"] is True and front["doi"] == "10.1234/x1"
    assert "(p.9, verified)" in note and "experts?" in note
    cards = z.read("Research EZ/Gap cards.md").decode("utf-8")
    assert "[[Smith2016x]]" in cards and "my RQ" in cards


# ------------------------------------------------------------------ 5 .ics
def test_ics_rfc5545(tmp_db):
    _fill_shortlist()
    store.save_card({"title": "Card, one; two", "quotes": [], "rq_scope": "A very long research question " * 8})
    ics = framing.to_ics(datetime(2026, 12, 11, 9, 0), 45, "Advisor meeting", now=datetime(2026, 12, 4, 8, 0))
    assert ics.endswith("\r\n") and "\n" not in ics.replace("\r\n", "")
    lines = ics.split("\r\n")[:-1]
    assert all(len(line.encode("utf-8")) <= 75 for line in lines)
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-1] == "END:VCALENDAR" and ics.count("BEGIN:VEVENT") == 1
    unfolded = ics.replace("\r\n ", "")
    assert "DTSTART:20261211T090000" in unfolded and "DTEND:20261211T094500" in unfolded
    assert "DTSTAMP:20261204T080000Z" in unfolded
    assert "Card\\, one\\; two" in unfolded and "\\n" in unfolded


# ------------------------------------------------------------------ 6 new since
def test_new_since_filter_and_known_dropped(tmp_db):
    _fill_shortlist()
    client = FakeClient()
    run = store.get_run("R1")
    run["created_at"] = "2026-11-01T10:00:00"
    out = ss.new_since(client, run, exclude=store.known_ids())
    flts = [p.get("filter", "") for path, p in client.log if path == "/works" and "search" in p]
    assert flts and all("from_publication_date:2026-11-01" in f for f in flts)
    ids = {r["openalex_id"] for r in out["rows"]}
    assert "W1" not in ids and "W3" not in ids                # already on the shortlist
    assert all(jt.passes(r.get("tier_tier", 0), 2) for r in out["rows"])
    assert out["counts"]["since"] == "2026-11-01"


def test_new_since_screen(tmp_db, monkeypatch):
    from ui.v2 import pending_ui
    at = _app()
    at.session_state["v2_lang"] = EN
    at.run()
    keys = {b.key for b in at.button}
    assert "pf_zi_btn" in keys and "pf_new_btn" not in keys      # FB-100: the history button replaced it
    _fill_shortlist()
    monkeypatch.setattr(pending_ui, "_openalex_key", lambda: "k")
    monkeypatch.setattr(pending_ui, "_client", lambda: FakeClient())
    at = _app()
    at.session_state["v2_lang"] = EN
    at.run()
    assert "pf_new_check" not in {b.key for b in at.button}      # inside the drawer, closed
    at.button(key="pf_hist_btn").click().run()                   # FB-100: "Check new" moved into the history drawer
    at.button(key="pf_new_btn").click().run()
    at.button(key="pf_new_check").click().run()
    assert not at.exception, [e.value for e in at.exception]
    res = at.session_state["pf_new_result"]
    assert res["rows"], res
    before = len(store.list_shortlist())
    from core import scout_search
    # select the first row of the result table, then save it
    at.session_state["pf_new_table"] = {"selection": {"rows": [0], "columns": [], "cells": []}}
    at.run()
    at.button(key="pf_new_save").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(store.list_shortlist()) == before + 1
    assert "pf_dialog" not in at.session_state                    # saving closes the drawer
    new_run = [r for r in store.list_runs() if r["run_id"].startswith("new_")][0]
    assert new_run["status"] == "done" and new_run["n_kept"] == 1
    assert screening.check_counts(scout_prisma.counts_from_log()) == []
    assert scout_search.NEW_SHOW_N >= len(res["rows"])


# ------------------------------------------------------------------ 7 Zotero import
class FakeItem:
    def __init__(self, key, title, doi="", year=2021, journal="J", first="Kim"):
        self.key, self.title, self.doi_norm, self.year, self.journal = key, title, doi, year, journal
        self.first_author, self.authors, self.is_academic = first, f"{first}, A.", True


class FakeReader:
    def list_collections(self):
        from core.zotero_models import ZoteroCollection
        return [ZoteroCollection("C1", "Thesis"), ZoteroCollection("C2", "Chapter 2", parent_key="C1")]

    def collection_items(self, key, include_subcollections=True):
        return [FakeItem("Z1", "Algorithm aversion in forecasting", doi="10.1234/x1", year=2016, first="Smith"),
                FakeItem("Z2", "A paper only in Zotero"),
                FakeItem("Z3", "A paper only in Zotero")], []


def test_zotero_preview_dedupe_and_import(tmp_db):
    from core import scout_zotero as sz
    _fill_shortlist()
    assert sz.collections(FakeReader()) == [("C1", "Thesis"), ("C2", " Chapter 2")]
    rows = sz.preview(FakeReader(), "C1")
    assert [r["status"] for r in rows] == ["known", "new", "known"]     # W1 by DOI; Z3 = duplicate title of Z2
    assert sz.import_rows(rows) == 1
    item = store.get_item("zotero:Z2")
    assert item["origin"] == "zotero" and item["tier"] == 0


def test_zotero_enrich_by_doi(tmp_db):
    from core import scout_zotero as sz

    class DoiClient(FakeClient):
        def get(self, path, params=None):
            if path == "/works" and (params or {}).get("filter", "").startswith("doi:"):
                self.log.append((path, dict(params)))
                return {"results": [WORKS[2]]}
            return super().get(path, params)

    rows = [sz.to_row(FakeItem("Z9", "Trust in AI advice", doi="10.1234/x3"))]
    rows[0]["status"] = "new"
    c = DoiClient()
    assert sz.enrich(rows, c) == 1
    assert rows[0]["openalex_id"] == "W3" and rows[0]["abstract"] and rows[0]["tier_tier"] >= 2
    assert c.log[0][1]["filter"] == "doi:10.1234/x3"


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_zotero_import_screen(tmp_db, monkeypatch, lang):
    from core import scout_zotero as sz
    monkeypatch.setattr(sz, "open_source", lambda *a, **k: (FakeReader(), sz.MODE_API, "zotero_ready_no_bbt"))
    at = _app()
    at.session_state["v2_lang"] = lang
    at.run()
    at.button(key="pf_zi_btn").click().run()
    at.button(key="pf_zi_connect").click().run()
    at.button(key="pf_zi_preview").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert MARK not in _all_text(at)
    at.button(key="pf_zi_add").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert {i["item_id"] for i in store.list_shortlist()} == {"zotero:Z1", "zotero:Z2"}


def test_zotero_not_found_message(tmp_db, monkeypatch):
    from core import scout_zotero as sz
    monkeypatch.setattr(sz, "open_source", lambda *a, **k: (None, sz.MODE_NONE, "zotero_offline"))
    at = _app()
    at.session_state["v2_lang"] = EN
    at.run()
    at.button(key="pf_zi_btn").click().run()
    at.button(key="pf_zi_connect").click().run()
    assert V2_TEXT[EN]["pf_zi_none"] in _all_text(at)


# ------------------------------------------------------------------ 8 Zotero push
class FakeResp:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body or {}, headers or {}

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, status=200):
        self.status, self.posts = status, []

    def post(self, url, data=None, headers=None, timeout=None):
        batch = json.loads(data)
        self.posts.append((url, headers, batch))
        if self.status != 200:
            return FakeResp(self.status)
        return FakeResp(200, {"successful": {str(i): {"key": "K"} for i in range(len(batch))}, "failed": {}})


def test_zotero_push_objects_and_skip(tmp_db):
    from core import zotero_push as zp
    _fill_shortlist()
    s = FakeSession()
    assert zp.push("123", "secret", session=s) == {"sent": 2, "failed": 0}
    url, headers, batch = s.posts[0]
    assert url == "https://api.zotero.org/users/123/items" and headers["Zotero-API-Key"] == "secret"
    assert headers["Zotero-API-Version"] == "3" and len(headers["Zotero-Write-Token"]) == 32
    parent, note = batch[0], batch[1]
    assert parent["itemType"] == "journalArticle" and parent["DOI"] == "10.1234/x1"
    assert parent["creators"][0] == {"creatorType": "author", "firstName": "Ann", "lastName": "Smith"}
    assert note["itemType"] == "note" and note["parentItem"] == parent["key"] and "experts?" in note["note"]
    assert all(ch in zp.KEY_ALPHABET for ch in parent["key"]) and len(parent["key"]) == 8
    s2 = FakeSession()
    assert zp.push("123", "secret", session=s2) == {"sent": 0, "failed": 0} and not s2.posts   # sent before


def test_zotero_push_errors(tmp_db):
    from core import zotero_push as zp
    _fill_shortlist()
    with pytest.raises(zp.ZoteroPushError) as e:
        zp.push("123", "k", session=FakeSession(403))
    assert e.value.code == "zp_forbidden"
    with pytest.raises(zp.ZoteroPushError) as e:
        zp.push("me", "k", session=FakeSession())
    assert e.value.code == "zp_no_user"


def test_zotero_push_screen_confirm(tmp_db, monkeypatch):
    from core import zotero_push as zp
    _fill_shortlist()
    monkeypatch.setenv("ZOTERO_USER_ID", "123")
    monkeypatch.setenv("ZOTERO_API_KEY", "secret")
    sent = {}
    monkeypatch.setattr(zp, "push", lambda user, key, **k: sent.update(user=user) or {"sent": 2, "failed": 0})
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "litreview")
    at.button(key="pf_zp_btn").click().run()
    at.button(key="pf_zp_send").click().run()
    assert V2_TEXT[EN]["pf_zp_confirm"].format(n=2) in _all_text(at) and not sent   # asks first
    at.button(key="pf_zp_yes").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert sent == {"user": "123"} and V2_TEXT[EN]["pf_zp_done"].format(sent=2, failed=0) in _all_text(at)


# ------------------------------------------------------------------ 9-11 small items
def test_wal_mode(tmp_db):
    conn = db.get_connection()
    assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    conn.close()


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_settings_privacy_and_zotero_box(tmp_db, lang):
    at = _app()
    at.session_state["v2_lang"] = lang
    _goto(at, "settings")
    assert not at.exception, [e.value for e in at.exception]
    text = _all_text(at)
    assert V2_TEXT[lang]["pf_privacy"] in text and V2_TEXT[lang]["pf_set_zot_title"] in text


def test_settings_zotero_save_checks_input(tmp_db, monkeypatch):
    import os
    monkeypatch.delenv("ZOTERO_USER_ID", raising=False)
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "settings")
    at.text_input(key="pf_set_zot_user").set_value("abc")
    at.text_input(key="pf_set_zot_key").set_value("k")
    at.button(key="pf_set_zot_save").click().run()
    assert V2_TEXT[EN]["pf_set_zot_bad"] in [e.value for e in at.error]
    at.text_input(key="pf_set_zot_user").set_value("42")
    at.text_input(key="pf_set_zot_key").set_value("k")
    at.button(key="pf_set_zot_save").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert os.environ.get("ZOTERO_USER_ID") == "42"
    os.environ.pop("ZOTERO_USER_ID", None)
    os.environ.pop("ZOTERO_API_KEY", None)


def test_citation_cff():
    cff = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    for k in ("cff-version", "message", "title", "authors", "version", "license"):
        assert cff.get(k), k
    assert cff["license"] == "AGPL-3.0-only"
