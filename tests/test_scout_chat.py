"""FB-93..FB-96 (Han 2026-12-05): idea box, agent team (LangGraph supervisor), chat with the agents,
uppercase headings, sticky header, one help component. Test list locked in docs/specs/scout-chat.md, section 8.
No network: fake LLM, fake OpenAlex client, fake HTTP sessions."""

from __future__ import annotations

import re
import sys
from html import escape
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import journal_tiers as jt, scout_agent as sa, scout_store as store, scout_trends as tr  # noqa: E402
from test_scout import FakeAsk, FakeClient, _all_text, _app, _graph, tmp_db  # noqa: E402,F401
from ui.v2.i18n import EN, LANG_NAMES, V2_TEXT  # noqa: E402

IDEA_VI = ("Tôi thấy hiện nay có một số người trẻ họ không tích cực làm việc nhưng cũng không nghỉ việc, "
           "tôi muốn tìm hiểu sâu hơn về động lực của họ.")


class TrendClient(FakeClient):
    """FakeClient + the OpenAlex group_by answer of the trend finder."""

    def get(self, path, params=None):
        if path == "/works" and (params or {}).get("group_by") == "publication_year":
            self.calls += 1
            groups = [{"key": str(y), "count": n} for y, n in ((2020, 50), (2021, 70), (2025, 150), (2026, 30))]
            return {"group_by": groups, "meta": {"count": 300}}
        return super().get(path, params)


def _codes(state):
    return [e["code"] for e in state["log"]]


@pytest.fixture
def no_quartiles(monkeypatch):
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)


# ------------------------------------------------------------------ core 1-13
def test_1_intake_with_llm(tmp_db, no_quartiles):
    g = _graph(FakeAsk(), TrendClient())
    run = sa.new_run(IDEA_VI, None, None, 0)
    st = sa.start(g, run)
    assert st["topic"] == "Algorithm aversion" and st["concepts"] == ["algorithm aversion", "algorithm appreciation"]
    assert 1 <= len(st["queries"]) <= 5 and st["queries"][0] == '"algorithm aversion"'
    assert "sc_intake_done" in _codes(st)
    r = store.get_run(run["run_id"])
    assert r["idea"] == IDEA_VI and r["topic"] == "Algorithm aversion"          # test 11 (idea stored)


@pytest.mark.parametrize("ask", [None, "broken"])
def test_2_intake_fallback(tmp_db, no_quartiles, ask):
    def broken(prompt, schema):
        if schema is sa.IdeaPlan:
            raise RuntimeError("rate limit")
        return FakeAsk()(prompt, schema)
    g = _graph(broken if ask else None, TrendClient())
    st = sa.start(g, sa.new_run("algorithm aversion in hiring", None, None, 0))
    assert "sc_intake_fallback" in _codes(st) and st["__pending__"]["round"] == 1
    assert st["queries"] == ['"algorithm aversion in hiring"']


def test_3_idea_word_count():
    assert not sa.idea_ok("two words") and sa.idea_ok("three words here")
    assert sa.idea_ok(" ".join(["w"] * 200)) and not sa.idea_ok("x" * (sa.IDEA_MAX_CHARS + 1))
    assert sa.idea_words(IDEA_VI) == len(IDEA_VI.split())
    assert sa.idea_words("我想了解年輕人的動機") == 5          # CJK: 2 characters = 1 word
    assert sa.idea_words("AI 銷售") == 2


def test_4_paper_trend():
    t = tr.paper_trend(TrendClient(), '"quiet quitting"', this_year=2026)
    assert (t["y0"], t["n0"], t["y1"], t["n1"], t["growth_pct"], t["total"]) == (2020, 50, 2025, 150, 200, 300)
    assert tr.trend_level(t) == "rising"
    flat = tr.paper_trend(type("C", (), {"get": lambda self, p, q=None: {"group_by": []}})(), "x", this_year=2026)
    assert flat["growth_pct"] is None and tr.trend_level(flat) == "new"
    tiny = {"group_by": [{"key": "2020", "count": 2}, {"key": "2025", "count": 1259}]}   # walk 05/12: +62850%
    em = tr.paper_trend(type("C", (), {"get": lambda self, p, q=None: tiny})(), "x", this_year=2026)
    assert em["growth_pct"] is None and tr.trend_level(em) == "rising"


class _Resp:
    def __init__(self, data=None, text=None, status=200):
        self.data, self.status_code, self.text = data, status, text or ""

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        if self.data is None:
            raise ValueError("not json")
        return self.data


def test_5_news_trend_and_skip(tmp_db, no_quartiles):
    pts = [{"date": f"2026{m:02d}01T000000Z", "value": v} for m, v in ((1, 1.0), (2, 1.0), (3, 1.0), (10, 2.0),
                                                                       (11, 2.0), (12, 2.0))]
    sess = type("S", (), {"get": lambda self, *a, **k: _Resp({"timeline": [{"data": pts}]})})()
    news = tr.news_trend('"quiet quitting"', session=sess)
    assert news["change_pct"] == 100 and news["peak"] == "2026-10"
    rate = type("S", (), {"get": lambda self, *a, **k: _Resp(None, "Please limit requests to one every 5 seconds")})()
    with pytest.raises(ValueError):
        tr.news_trend("x", session=rate)

    def down(term):
        raise TimeoutError("slow")
    g = sa.build_graph("k", FakeAsk(), client=TrendClient(), checkpointer=sa.open_checkpointer(),
                       abstract_fetch=lambda doi: "", news_fetch=down)
    st = sa.start(g, sa.new_run(IDEA_VI, None, None, 0))
    assert "sc_trend_news_skip" in _codes(st) and st["__pending__"]["round"] == 1


def test_6_web_facts(tmp_db):
    with pytest.raises(ValueError):
        tr.web_facts("x", "")
    seen = {}

    class S:
        def post(self, url, json=None, headers=None, timeout=None):
            seen.update(url=url, json=json, auth=headers["Authorization"])
            return _Resp({"results": [{"title": " Quiet  quitting stats ", "url": "https://a.example/1"},
                                      {"title": "B", "url": "https://b.example/2"}]})
    facts = tr.web_facts('"quiet quitting"', "tvly-test", session=S())
    assert facts[0] == {"title": "Quiet quitting stats", "url": "https://a.example/1"}
    assert seen["url"] == tr.TAVILY_URL and seen["auth"] == "Bearer tvly-test"
    assert seen["json"]["search_depth"] == "basic"


def test_7_node_order(tmp_db, no_quartiles):
    g = _graph(FakeAsk(), TrendClient())
    order = []
    sa.start(g, sa.new_run(IDEA_VI, None, None, 0), on_node=lambda n, u: order.append(n))   # 5 papers: no broaden
    assert order == ["intake", "confirm_keywords", "coordinator", "trend_finder", "coordinator",
                     "search_openalex", "coordinator", "score_and_draft", "coordinator"]


def test_8_broaden_once(tmp_db, no_quartiles):
    g = _graph(FakeAsk(), TrendClient())
    order = []
    st = sa.start(g, sa.new_run(IDEA_VI, None, None, 1), on_node=lambda n, u: order.append(n))   # Tier 1: few papers
    assert order.count("search_openalex") == 2 and "sc_search_broaden" in _codes(st)
    assert st["__pending__"]["round"] == 1


def test_9_10_resume_and_legacy_review(tmp_db, no_quartiles):
    g = _graph(FakeAsk(), TrendClient())
    run = sa.new_run(IDEA_VI, None, None, 0)
    sa.start(g, run)
    st = sa.resume(_graph(FakeAsk(), TrendClient()), run["thread_id"], {"W1": {}, "W2": {}})   # app restart
    assert st["__next__"] == [] and len(store.list_shortlist()) == 2
    # a review left by the older graph has none of the stage flags: after the review it saves, nothing reruns
    legacy = {"round": 1, "reviewed_round": 1, "ranked_round": 1, "trend_done": True, "searches": 1}
    assert sa.route(legacy) == "persist_library"
    assert sa.route(dict(legacy, want_snowball=True)) == "snowball"


def test_11_idea_column_on_old_db(tmp_db):
    import core.db as db
    conn = db.get_connection()
    conn.execute("DROP TABLE IF EXISTS scout_runs")
    conn.execute("CREATE TABLE scout_runs (run_id TEXT PRIMARY KEY, thread_id TEXT, topic TEXT, queries TEXT, "
                 "year_from INTEGER, year_to INTEGER, min_tier INTEGER, status TEXT, created_at TEXT, log TEXT)")
    conn.commit()
    store.ensure_tables(conn)
    cols = {r[1] for r in db.get_connection().execute("PRAGMA table_info(scout_runs)")}
    assert "idea" in cols


ALL_CODES = ["sc_idea_received", "sc_intake_done", "sc_intake_fallback", "sc_queries_user", "sc_hand_off",
             "sc_hand_off_broaden", "sc_ask_user", "sc_wrap_up", "sc_trend_papers", "sc_trend_papers_new", "sc_trend_papers_emerged",
             "sc_trend_papers_skip", "sc_trend_level_rising", "sc_trend_level_steady", "sc_trend_level_falling",
             "sc_trend_level_new", "sc_trend_news", "sc_trend_news_flat", "sc_trend_news_skip", "sc_trend_web",
             "sc_trend_web_skip", "sc_search_broaden", "sc_search_done", "sc_abstracts_filled", "sc_drafts_done",
             "sc_drafts_failed", "sc_drafts_skipped", "sc_rank_done", "sc_review_done", "sc_snowball_done", "sc_saved",
             "sc_topic_low", "sc_keywords_ask", "sc_keywords_chosen"]


def test_12_every_code_translated_and_has_a_speaker():
    src = (ROOT / "core" / "scout_agent.py").read_text(encoding="utf-8")
    emitted = set(re.findall(r'_ev\("\w+", "(sc_\w+?)"', src)) | {"sc_trend_level_" + x for x in
                                                                  ("rising", "steady", "falling", "new")}
    emitted.discard("sc_trend_level_")
    assert emitted <= set(ALL_CODES), emitted - set(ALL_CODES)
    for lang in LANG_NAMES:
        for code in ALL_CODES:
            assert "ev_" + code in V2_TEXT[lang], (lang, code)
    for node in re.findall(r'_ev\("(\w+)"', src):
        assert node in sa.AGENT_OF


def test_13_chat_messages(monkeypatch):
    from ui.v2 import scout_chat as chat
    monkeypatch.setattr(chat, "lang", lambda: EN)
    monkeypatch.setattr("ui.v2.common.lang", lambda: EN)
    events = [{"code": "node", "params": {"node": "intake"}},
              {"code": "sc_intake_done", "params": {"title": "T", "concepts": "a; b", "n_concepts": 2, "n_queries": 3}},
              {"code": "llm_try", "params": {"model": "x"}},
              {"code": "node", "params": {"node": "coordinator"}},
              {"code": "sc_hand_off", "params": {"to": "mimi", "term": '"a"'}},
              {"node": "trend_finder", "code": "sc_trend_level_rising", "params": {"term": "a"}},
              {"node": "score_and_draft", "code": "sc_abstracts_filled", "params": {"found": 0}},
              {"node": "score_and_draft", "code": "sc_rank_done", "params": {"n": 5, "t1": 1, "t2": 2, "t3": 2, "top": ""}},
              {"node": "human_review", "code": "sc_review_done", "params": {"round": 1, "kept": 2, "shown": 5}},
              {"node": "trend_finder", "code": "sc_not_a_code", "params": {}}]
    msgs = chat.chat_messages(events, "my idea")
    assert [m["who"] for m in msgs] == ["user", "alvin", "alvin", "mimi", "bella", "user"]
    assert msgs[0]["text"] == "my idea" and "MiMi" in msgs[2]["text"]
    assert all(m["sticker"] == "" and m.get("trace") for m in msgs)     # Section 12: no detached stickers, Tier 2 trace always present
    assert not any("sc_" in m["text"] or "llm_try" in m["text"] for m in msgs)
    html = chat.chat_html(msgs, typing="leo")
    assert html.count('class="rez-row rez-me"') == 2 and "rez-typing" in html and "data:image/png;base64," in html
    assert "rez-trace" in html and "rez-sticker" not in html
    assert chat.nodes_done(events)[:3] == ["intake", "coordinator", "trend_finder"]
    strip = chat.graph_strip_html(["intake"], "trend_finder")           # Section 12: 5 compact pills on 1 row, no arrows
    assert all(V2_TEXT[EN]["sc_layer_" + n] in strip for n, _ in chat.STRIP)
    assert "rez-arrow" not in strip and "Editor" in strip
    assert "rez-node-hitl" in chat.graph_strip_html(["intake"], None, hitl="keywords")
    assert "rez-node-hitl" in chat.graph_strip_html(["intake", "trend_finder"], None, hitl="review")


# ------------------------------------------------------------------ UI 14-20 (AppTest)
@pytest.mark.parametrize("lang", LANG_NAMES)
def test_14_idea_box_in_three_languages(tmp_db, lang, monkeypatch):
    from ui.v2 import page_scout
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "k")
    at = _app()
    at.session_state["v2_lang"] = lang
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    keys = {getattr(w, "key", None) for w in list(at.text_input) + list(at.text_area)}
    assert "sc_topic" not in keys and "sc_queries" not in keys and "sc_idea" in keys
    assert at.button(key="sc_run").label == V2_TEXT[lang]["sc_run"]
    assert at.button(key="sc_example_1") and at.button(key="sc_example_2")
    html = " ".join(str(getattr(e, "proto", "")) for e in at.get("html"))
    assert all(name in html for name in ("Alvin", "MiMi", "Leo", "Bella"))
    assert V2_TEXT[lang]["sc_idea_words"].format(n=0, max=sa.IDEA_MAX_CHARS) in _all_text(at)


def test_15_example_and_word_limit(tmp_db, monkeypatch):
    from ui.v2 import page_scout
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "k")
    at = _app()
    at.session_state["v2_lang"] = EN
    at.run()
    at.button(key="sc_example_2").click().run()
    assert at.text_area(key="sc_idea").value == V2_TEXT[EN]["sc_example_2_text"]
    at.text_area(key="sc_idea").set_value("two words").run()
    at.button(key="sc_run").click().run()
    assert V2_TEXT[EN]["sc_idea_too_short"].format(min=sa.IDEA_MIN_WORDS) in _all_text(at)
    assert not at.session_state["sc_thread"] if "sc_thread" in at.session_state else True


def test_16_17_chat_opens_and_replays(tmp_db, no_quartiles, monkeypatch):
    from ui.v2 import page_scout
    monkeypatch.setattr(page_scout, "_graph", lambda *a, **k: _graph(FakeAsk(), TrendClient()))
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "k")
    at = _app()
    at.session_state["v2_lang"] = EN
    at.run()
    at.text_area(key="sc_idea").set_value(IDEA_VI)
    at.button(key="sc_run").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["sc_chat"]["mode"] == "live"
    for _ in range(25):    # bubbles appear 2 per tick; then the dialog shows "See the N papers"
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        if any(getattr(b, "key", None) == "sc_chat_see" for b in at.button):
            break
    html = " ".join(str(getattr(e, "proto", "")) for e in at.get("html"))
    assert "Alvin" in html and "rez-bubble" in html
    at.button(key="sc_chat_see").click().run()
    assert "sc_chat" not in at.session_state
    assert V2_TEXT[EN]["sc_review_title_main"] in _all_text(at)            # the review below is unchanged
    at.button(key="sc_chat_replay").click().run()
    assert at.session_state["sc_chat"]["mode"] == "replay"
    html = " ".join(str(getattr(e, "proto", "")) for e in at.get("html"))
    assert "MiMi" in html and "rez-me" in html


def test_18_css_rules():
    css = (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8")
    assert "text-transform: uppercase !important" in css and '[role="dialog"] h2' in css
    assert "position: sticky" in css and ".st-key-page_head" in css and "overflow-x: clip" in css
    assert "overflow-x: hidden; padding-top" not in css            # hidden would break sticky
    assert css.count('[class*="st-key-help_"] [data-testid="stPopoverButton"] {') == 1   # one help component
    assert ".rez-bubble" in css and ".st-key-sc_chat_scroll" in css


def test_19_help_buttons_come_from_help_tip():
    for p in (ROOT / "ui" / "v2").glob("page_*.py"):
        src = p.read_text(encoding="utf-8")
        assert 'st.popover("?"' not in src, p.name
    assert 'st.popover("?", key=f"help_{key}"' in (ROOT / "ui" / "v2" / "common.py").read_text(encoding="utf-8")


def test_21_persona_lines_complete_and_format(tmp_db, no_quartiles, monkeypatch):
    """Persona lines (external AI, 05/12): every chat_sc_* key exists in 3 languages with the same placeholders,
    and a full fake run turns every chat event into a bubble (a missing placeholder would drop it silently)."""
    import string
    from ui.v2 import scout_chat as sc
    names = lambda s: {f[1] for f in string.Formatter().parse(s) if f[1]}  # noqa: E731
    keys = [k for k in V2_TEXT[EN] if k.startswith("chat_sc_")]
    assert len(keys) >= 33
    for k in keys:
        sets = [names(V2_TEXT[lg][k]) for lg in LANG_NAMES]
        assert sets[0] == sets[1] == sets[2], k
    monkeypatch.setattr(sc, "lang", lambda: EN)
    monkeypatch.setattr("ui.v2.common.lang", lambda: EN)
    run = sa.new_run(IDEA_VI, None, None, 1)          # Tier 1: few papers, so the broaden lines run too
    g = _graph(FakeAsk(), TrendClient())
    sa.start(g, run)
    st = sa.resume(g, run["thread_id"], {"W1": {}}, snowball=True)
    log = st["log"]
    events = [e for e in log if e["code"].startswith("sc_") and e["code"] != "sc_idea_received"
              and not (e["code"] == "sc_abstracts_filled" and int((e.get("params") or {}).get("found") or 0) <= 0)]
    bubbles = sc.chat_messages(log, IDEA_VI)
    assert len(bubbles) == len(events) + 1
    assert all(b.get("trace") for b in bubbles)
    assert not any("RQ" in b["text"] for b in bubbles if b["who"] == "bella")


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_22_tavily_key_field_in_settings(tmp_db, lang, monkeypatch):
    """Han 05/12: the Tavily key (MiMi's web sources) is entered on the Settings page like the other keys."""
    from test_scout import _goto
    from ui.api_settings import API_TEXT
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    at = _app()
    at.session_state["v2_lang"] = lang
    _goto(at, "settings")
    assert not at.exception, [e.value for e in at.exception]
    text = _all_text(at)
    assert API_TEXT[lang]["tavily_header"] in text and API_TEXT[lang]["tavily_hint"] in text
    assert at.text_input(key="in_TAVILY_API_KEY").value == ""


def test_23_tavily_key_check():
    seen = {}

    class S:
        def __init__(self, code):
            self.code = code

        def get(self, url, headers=None, timeout=None):
            seen.update(url=url, auth=headers["Authorization"])
            return type("R", (), {"status_code": self.code})()
    assert tr._check_tavily("tvly-good", session=S(200)) == (True, "HTTP 200")
    assert seen == {"url": "https://api.tavily.com/usage", "auth": "Bearer tvly-good"}
    assert tr._check_tavily("tvly-bad", session=S(401))[0] is False
    assert tr._check_tavily("")[0] is False

# ------------------------------------------------------------------ Section 12 (HITL #1 + 5-pill strip + 2-tier chat)
class KeywordAsk(FakeAsk):
    def __call__(self, prompt, schema):
        if schema is sa.IdeaPlan:
            self.calls.append("IdeaPlan")
            return sa.IdeaPlan(
                anchor="quiet quitting",
                synonyms=["work disengagement"],
                facets=["young employees", "Vietnam"],
                title="Quiet quitting among young workers",
                phenomenon="Young employees do the minimum without leaving.",
                concepts=["quiet quitting", "work motivation"],
                queries=['"quiet quitting"', '"quiet quitting" "young employees"'],
                keyword_options=["quiet quitting", "young employees", "work motivation",
                                 "work disengagement", "hospitality industry"],
            )
        return super().__call__(prompt, schema)


def test_24_section12_intake_keyword_options_and_hitl1_graph(tmp_db, no_quartiles):
    """HITL #1 pauses at confirm_keywords with 5 English options; 1 or 2 keywords rebuild anchored queries."""
    from core import scout_relevance as sr
    prompt = sa.intake_prompt("Tôi muốn tìm hiểu quiet quitting ở nhân viên trẻ")
    assert "keyword_options" in prompt and "5" in prompt
    ckpt = sa.open_checkpointer()
    g = sa.build_graph("k", KeywordAsk(), client=TrendClient(), checkpointer=ckpt,
                       abstract_fetch=lambda doi: "", confirm_keywords=True)
    run = sa.new_run(IDEA_VI, 2018, 2026, 2)
    order = []
    st1 = sa.start(g, run, on_node=lambda n, u: order.append(n))
    assert order == ["intake"]
    pend = st1["__pending__"]
    assert pend["kind"] == "keywords" and len(pend["options"]) == 5 and pend["min"] == 1 and pend["max"] == 2
    assert "sc_keywords_ask" in _codes(st1)

    # Resume from a fresh graph on the same SQLite checkpointer with 2 keywords -> pair anchor
    g2 = sa.build_graph("k", KeywordAsk(), client=TrendClient(), checkpointer=sa.open_checkpointer(),
                        abstract_fetch=lambda doi: "", confirm_keywords=True)
    st2 = sa.resume_keywords(g2, run["thread_id"], ["quiet quitting", "young employees"],
                             on_node=lambda n, u: order.append(n))
    assert "confirm_keywords" in order and "trend_finder" in order and "search_openalex" in order and "score_and_draft" in order
    assert st2["anchor"] == "quiet quitting + young employees"
    assert st2["queries"][0] == '"quiet quitting" "young employees"'
    assert "sc_keywords_chosen" in _codes(st2)
    assert st2["__pending__"]["kind"] == "review"

    # Pair topic_match prioritizes matching BOTH keywords; broaden never drops to a single wide keyword
    both = sr.compute_topic_match("Quiet quitting among young employees", "", st2["anchor"])
    one = sr.compute_topic_match("Quiet quitting in general", "", st2["anchor"])
    assert both["topic_match"] > one["topic_match"] > 0
    wider = sr.build_broadened_queries(st2["anchor"], [], ["Vietnam"], st2["queries"])
    assert all("quiet quitting" in q.lower() and "young employees" in q.lower() for q in wider)

    # Caller-supplied queries bypass HITL #1 cleanly
    run_q = sa.new_run("custom", None, None, 0)
    run_q["input"]["queries"] = ['"algorithm aversion"']
    st_q = sa.start(g, run_q)
    assert st_q["__pending__"]["kind"] == "review"


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_25_section12_ui_hitl1_validation_resume_and_reopen(tmp_db, no_quartiles, lang, monkeypatch):
    """UI chat pauses at HITL #1 in all 3 languages: 0 or >2 keywords locks confirm, 1-2 resumes to HITL #2."""
    from ui.v2 import page_scout
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "k")
    monkeypatch.setattr(page_scout, "_graph", lambda *a, **k: sa.build_graph(
        "k", KeywordAsk(), client=TrendClient(), checkpointer=sa.open_checkpointer(),
        abstract_fetch=lambda doi: "", confirm_keywords=True))
    at = _app()
    at.session_state["v2_lang"] = lang
    at.run()
    at.text_area(key="sc_idea").set_value(IDEA_VI)
    at.button(key="sc_run").click().run()
    assert not at.exception, [e.value for e in at.exception]
    thread = at.session_state["sc_thread"]
    pills_key = f"sc_kw_pills_{thread}"
    custom_key = f"sc_kw_custom_{thread}"

    # Default 1 keyword selected -> Confirm enabled; strip highlights Alvin (HITL #1) and shows 5 labels
    assert at.button(key="sc_kw_confirm").disabled is False
    html = " ".join(str(getattr(e, "proto", "")) for e in at.get("html"))
    assert "State · HITL #1" in html and "Tool Node" in html and "Conditional Loop" in html
    assert "HITL #2 · interrupt()" in html
    for who in ("alvin", "mimi", "leo", "bella", "user"):
        assert f'<small>{escape(V2_TEXT[lang]["sc_role_" + who])}</small>' in html
    assert V2_TEXT[lang]["sc_chat_bubble_hint"] not in _all_text(at)
    assert "rez-trace" in html and "rez-arrow" not in html

    # 0 keywords -> disabled + reminder
    at.session_state[pills_key] = []
    at.run()
    assert at.button(key="sc_kw_confirm").disabled is True
    assert V2_TEXT[lang]["sc_kw_need_one"] in _all_text(at)

    # 3 keywords (2 pills + 1 custom) -> disabled + warning
    opts = at.session_state["sc_values"]["__pending__"]["options"]
    at.session_state[pills_key] = opts[:2]
    at.text_input(key=custom_key).set_value("extra topic").run()
    assert at.button(key="sc_kw_confirm").disabled is True
    assert V2_TEXT[lang]["sc_kw_too_many"].format(n=3, max=2) in _all_text(at)

    # Close chat while paused at HITL #1 -> Screen 1 banner lets user reopen HITL #1
    at.button(key="sc_kw_later").click().run()
    assert "sc_chat" not in at.session_state
    assert any(b.key == "sc_kw_reopen" for b in at.button)
    at.button(key="sc_kw_reopen").click().run()
    assert "sc_chat" in at.session_state

    # Pick valid 2 keywords (1 pill + 1 custom) and confirm -> frog bubble + MiMi -> Leo -> Bella -> HITL #2
    at.session_state[pills_key] = [opts[0]]
    at.text_input(key=custom_key).set_value("Vietnam").run()
    assert at.button(key="sc_kw_confirm").disabled is False
    at.button(key="sc_kw_confirm").click().run()
    for _ in range(20):
        at.run()
        if any(getattr(b, "key", None) == "sc_chat_see" for b in at.button):
            break
    html2 = " ".join(str(getattr(e, "proto", "")) for e in at.get("html"))
    assert "Vietnam" in html2 and "rez-node-hitl" in html2
    at.button(key="sc_chat_see").click().run()
    assert V2_TEXT[lang]["sc_review_title_main"] in _all_text(at)


def test_26_section12_css_single_row_strip_and_trace():
    css = (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8")
    strip = css.split(".rez-strip {", 1)[1].split("}", 1)[0]
    assert "grid-template-columns: repeat(5," in strip
    assert "overflow-x: auto" in strip
    stage = css.split(".st-key-sc_chat_scroll {", 1)[1].split("}", 1)[0]
    assert "overflow-y: auto" in stage
    assert ".rez-node-hitl" in css and ".rez-trace" in css



@pytest.mark.parametrize("lang", LANG_NAMES)
def test_chat_invites_bubble_play_while_waiting_for_intake(lang, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from ui.v2 import page_scout

    current = ""
    monkeypatch.setattr(page_scout, "_chat_events", lambda _: ([], True, current, {}))
    monkeypatch.setattr(page_scout.bg_jobs, "get", lambda _: {})
    at = AppTest.from_string(
        "from ui.v2.page_scout import _chat_dialog\n"
        "_chat_dialog()\n"
    )
    at.session_state["v2_lang"] = lang
    at.session_state["sc_chat"] = {"mode": "live", "job": "test-job", "idea": IDEA_VI}
    at.run()
    assert not at.exception
    hint = V2_TEXT[lang]["sc_chat_bubble_hint"]
    assert hint in _all_text(at)

    current = "intake"
    at.run()
    assert hint in _all_text(at)

    current = "trend_finder"
    at.run()
    assert not at.exception
    assert hint not in _all_text(at)
