"""Screen 1 UX batch 2 (Hân 2026-12-05, FB-98..112, spec docs/specs/archive/scout-ux-2.md, tests T5-T17).
Offline: fake LLM, fake OpenAlex client, temporary DB. T1-T4 (FB-97) are in test_scout_relevance.py."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import journal_tiers as jt, scout_agent as sa, scout_store as store  # noqa: E402
from test_scout import FakeAsk, FakeClient, _all_text, _app, _confirm_search, _goto, _graph, tmp_db  # noqa: E402,F401
from ui.v2.i18n import EN, LANG_NAMES, V2_TEXT, VI, ZH  # noqa: E402


@pytest.fixture
def scout(tmp_db, monkeypatch):
    """Screen 1 with the fake graph; returns a function that runs one search and closes the chat."""
    from ui.v2 import page_scout
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    monkeypatch.setattr(page_scout, "_graph", lambda *a, **k: _graph(FakeAsk()))
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "k")
    monkeypatch.setattr(page_scout, "_ask", lambda on_status=None, grounded=False: FakeAsk())

    def run(lang=EN):
        at = _app()
        at.session_state["v2_lang"] = lang
        _goto(at, "scout-idea")
        at.text_area(key="sc_idea").set_value("algorithm aversion in hiring decisions")
        at.button(key="sc_run").click().run()
        _confirm_search(at)
        at.session_state["sc_chat"] = None          # the user closed the chat dialog
        at.run()
        return at
    return run


def _keys(at, kind="button"):
    return [getattr(e, "key", None) for e in getattr(at, kind)]


# ------------------------------------------------------------------ T5 FB-98 / FB-99
@pytest.mark.parametrize("lang", LANG_NAMES)
def test_t5_prompt_buttons_and_tip(tmp_db, lang):
    at = _app()
    at.session_state["v2_lang"] = lang
    _goto(at, "scout-idea")
    assert not at.exception, [e.value for e in at.exception]
    T = V2_TEXT[lang]
    assert not any(e.label in {"Hướng dẫn trò chuyện", "Chat guide", "聊天指南"} for e in at.expander)
    captions = [c.value for c in at.caption]
    assert captions[captions.index(T["sc_idea_tip"]) + 1] == T["sc_idea_words"].format(n=0, max=2000)
    labels = {b.key: b.label for b in at.button}
    assert labels["sc_example_1"] == T["sc_example_1"] and labels["sc_example_2"] == T["sc_example_2"]
    assert any(T["sc_options"] in str(p.proto) for p in at.get("popover"))   # "Search settings" popover
    # "Let's chat!" and the settings come before the agent team strip
    order = [getattr(e, "key", None) or str(getattr(e, "value", "")) for e in at.main]
    flat = _all_text(at)
    assert T["sc_team_title"] in flat
    src = (ROOT / "ui" / "v2" / "page_scout.py").read_text(encoding="utf-8")
    assert src.index('key="sc_run_row"') < src.index('t("sc_team_title")') < src.index("render_team()")
    meta_box = at.get_by_key("sc_idea_meta")
    assert [b.key for b in meta_box.button] == ["sc_example_1", "sc_example_2"]
    run_row_keys = {b.key for b in at.get_by_key("sc_run_row").button}
    assert "sc_run" in run_row_keys and not ({"sc_example_1", "sc_example_2"} & run_row_keys)
    assert order.index("sc_example_1") < order.index("sc_example_2") < order.index("sc_run")
    for i in (1, 2):
        at.button(key=f"sc_example_{i}").click().run()
        assert not at.exception
        assert at.text_area(key="sc_idea").value == T[f"sc_example_{i}_text"]


def test_t5_labels_in_three_languages():
    for lang, labels in zip(LANG_NAMES, (
        ("Nghỉ việc âm thầm", "Chatbot bán hàng"),
        ("Quiet quitting", "Sales chatbot"),
        ("安靜離職", "銷售聊天機器人"),
    )):
        assert (V2_TEXT[lang]["sc_example_1"], V2_TEXT[lang]["sc_example_2"]) == labels
    assert V2_TEXT[VI]["sc_options"] == "Thiết lập tìm kiếm"
    for k in ("sc_idea_tip", "sc_example_1", "sc_example_2", "sc_options", "sc_chat_title", "pf_hist_btn", "sc_rq",
              "sc_translate", "sc_filter_title", "sc_close_btn"):
        assert all(V2_TEXT[l].get(k) for l in LANG_NAMES), k


# ------------------------------------------------------------------ T6 FB-100 names and date filter
def test_t6_history_name_and_range(tmp_db, monkeypatch):
    from ui.v2 import pending_ui
    store.start_run("R1", "scout-R1", "Spiritual tourism research", 2015, 2026, 2)
    store.update_run("R1", anchor="spiritual tourism", status="done")
    store._exec("UPDATE scout_runs SET created_at = ? WHERE run_id = ?", ("2026-12-05T14:07:00", "R1"))
    store.start_run("R2", "scout-R2", "Quiet quitting and motivation of young workers", 2015, 2026, 2)
    store._exec("UPDATE scout_runs SET created_at = ? WHERE run_id = ?", ("2026-10-01T09:30:00", "R2"))
    r1, r2 = store.get_run("R1"), store.get_run("R2")
    assert store.run_keywords(r1) == "spiritual tourism"
    assert 1 <= len(store.run_keywords(r2).split()) <= 4                     # no anchor: first title words
    for lg in LANG_NAMES:
        monkeypatch.setattr("ui.v2.common.lang", lambda lg=lg: lg)
        name = pending_ui.history_name(r1)
        assert "05" in name and "12" in name and "2026" in name and "14:07" in name and "spiritual tourism" in name
    monkeypatch.setattr("ui.v2.common.lang", lambda: VI)
    assert pending_ui.history_name(r1) == "Lượt tìm ngày 05 tháng 12 năm 2026 lúc 14:07 (spiritual tourism)"
    ids = [r["run_id"] for r in store.runs_between(date(2026, 12, 1), date(2026, 12, 31))]
    assert ids == ["R1"]
    assert {r["run_id"] for r in store.runs_between(None, None)} == {"R1", "R2"}


# ------------------------------------------------------------------ T7 / T8 FB-100 history sub-page, FB-101 no strip
def test_t7_t8_history_drawer_open_and_keep(scout):
    at = scout()
    thread = at.session_state["sc_thread"]
    first = at.session_state["sc_values"]["shown"][0]["openalex_id"]
    at.button(key="sc_new_search").click().run()                             # back to the form, run still pending
    assert "sc_short_strip" not in str(_keys(at, "main"))
    assert not any((k or "").startswith("sc_short") for k in _keys(at))     # FB-101: no shortlist strip
    assert not any(k in ("pf_hist_btn", "pf_zi_btn") for k in _keys(at))    # UX-3 (item 11): moved to sidebar sub-pages
    _goto(at, "scout-history")
    assert not at.exception, [e.value for e in at.exception]
    run_id = store.list_runs()[0]["run_id"]
    card = at.get_by_key(f"pf_hist_card_{run_id}")
    meta = at.get_by_key(f"pf_hist_meta_{run_id}")
    assert len(meta.markdown) == 1 and len(meta.caption) == 1
    assert [b.key for b in card.button] == [f"pf_hist_open_{run_id}"]
    at.button(key=f"pf_hist_open_{run_id}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["sc_thread"] == thread and not at.dataframe
    session = at.get_by_key("sc_topic_row")
    assert session.button(key="sc_chat_replay").label == V2_TEXT[EN]["sc_chat_replay"]
    assert any((k or "").startswith("sc_open_") for k in _keys(at))          # st.switch_page landed on Screen 1
    _goto(at, "scout-idea")  # Keep subsequent AppTest interactions on the idea subpage
    # a pending run reopens its normal review; Keep there ticks the row
    at.button(key=f"sc_open_{first}").click().run()
    at.button(key="sc_pop_keep").click().run()
    assert at.session_state[f"sc_kept_{thread}_1"].get(first)


def test_t7_keep_from_a_finished_run(scout):
    at = scout()
    thread = at.session_state["sc_thread"]
    shown = at.session_state["sc_values"]["shown"]
    first, second = shown[0]["openalex_id"], shown[1]["openalex_id"]
    at.session_state["sc_pop"] = {"thread": thread, "rnd": 1, "iid": first}
    at.run()
    at.button(key="sc_pop_keep").click().run()
    at.button(key=f"sc_save_{thread}_1").click().run()                       # run done, first in the shortlist
    assert not at.exception, [e.value for e in at.exception]
    assert [i["item_id"] for i in store.list_shortlist()] == [first]
    assert not at.sidebar.get("progress")
    at.session_state["sc_chat"] = None
    at.run()
    from ui.v2 import page_scout
    at.session_state[page_scout.HIST_KEY] = thread                          # what "Open history" sets
    at.session_state["sc_values"] = None
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert V2_TEXT[EN]["sc_hist_back"] in [b.label for b in at.button]
    assert not any((k or "").startswith("sc_save_") for k in _keys(at))      # no save bar in history mode
    at.session_state["sc_pop"] = {"thread": thread, "rnd": 1, "iid": second}
    at.run()
    at.button(key="sc_pop_keep").click().run()                               # straight to the shortlist
    assert not at.exception, [e.value for e in at.exception]
    assert {i["item_id"] for i in store.list_shortlist()} == {first, second}


# ------------------------------------------------------------------ T9 FB-103 / 104 / 105
def test_t9_chat_title_no_gdelt_links(tmp_db, monkeypatch):
    from ui.v2 import scout_chat as chat
    assert V2_TEXT[VI]["sc_chat_title"] == "Trò chuyện cùng nhóm trợ lý"
    assert "GDELT" not in " ".join(V2_TEXT[l]["chat_sc_trend_web_skip"] for l in LANG_NAMES)
    src = (ROOT / "ui" / "v2" / "page_scout.py").read_text(encoding="utf-8")
    assert "news_fetch=None" in src                                          # MiMi makes no GDELT call
    monkeypatch.setattr(chat, "lang", lambda: EN)
    monkeypatch.setattr("ui.v2.common.lang", lambda: EN)
    ev = [{"node": "trend_finder", "code": "sc_trend_web",
           "params": {"n": 2, "titles": "A · B", "links": [{"title": "Story A", "url": "https://example.org/a"},
                                                           {"title": "Bad", "url": "javascript:alert(1)"}]}}]
    msgs = chat.chat_messages(ev)
    assert [lk["url"] for lk in msgs[0]["links"]] == ["https://example.org/a"]
    html = chat.chat_html(msgs)
    assert 'href="https://example.org/a"' in html and 'target="_blank"' in html and "noopener" in html
    assert "javascript:" not in html


# ------------------------------------------------------------------ T10 / T11 FB-106 / 107 / 109 / 111 + UX-3 (5, 6, 8, 9)
@pytest.mark.parametrize("lang", LANG_NAMES)
def test_t10_t11_popup_no_k_n_no_curiosity(scout, lang):
    at = scout(lang)
    thread = at.session_state["sc_thread"]
    keys = _keys(at)
    assert not any((k or "").startswith(("sc_kbtn_", "sc_nbtn_")) for k in keys)       # FB-106
    assert not any((k or "").startswith("sc_cur_") for k in _keys(at, "text_input"))   # FB-111
    assert not any((k or "").startswith("sc_snow_") for k in _keys(at, "toggle"))      # UX-3 (item 9): no snowball toggle
    assert not at.dataframe                                                            # UX-3 (item 5): st.columns table
    flat_table = _all_text(at)
    for col_k in ("b5_match", "sc_col_year", "sc_col_title", "sc_col_journal", "sc_col_tier", "b5_picked"):
        assert V2_TEXT[lang][col_k] in flat_table
    first = at.session_state["sc_values"]["shown"][0]
    at.button(key=f"sc_open_{first['openalex_id']}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    labels = {b.key: b.label for b in at.button}
    assert labels["sc_pop_keep"] == V2_TEXT[lang]["sc_keep_btn"]
    assert labels["sc_pop_discard"] == V2_TEXT[lang]["sc_discard_btn"]                 # UX-3 (item 8)
    assert labels["sc_pop_close"] == V2_TEXT[lang]["sc_close_btn"]
    assert "(K)" not in labels["sc_pop_keep"] and "(N)" not in str(labels.values())
    if first.get("motivation"):                                                        # UX-3 (item 6): Motivation only
        assert V2_TEXT[lang]["sc_motivation"] in _all_text(at)
        assert V2_TEXT[lang]["sc_draft_note"] in _all_text(at)
    assert V2_TEXT[lang]["sc_rq"] not in _all_text(at)
    at.button(key="sc_pop_close").click().run()
    assert "sc_pop" not in at.session_state or not at.session_state["sc_pop"]
    assert not at.session_state[f"sc_kept_{thread}_1"].get(first["openalex_id"])     # Close keeps nothing


def test_t11_no_curiosity_text_anywhere():
    src = (ROOT / "ui" / "v2" / "page_scout.py").read_text(encoding="utf-8")
    assert "sc_curiosity" not in src.replace("# FB-111", "")


def test_t11_map_pick_opens_popup(monkeypatch):
    from types import SimpleNamespace
    from ui.v2 import page_scout
    nodes = [{"kind": "seed", "index": 0, "id": "W1"}, {"kind": "neigh", "index": 4, "id": "W9"}]
    state = {"c": {"selection": {"selected": [{"data_type": "node", "data_indices": [1]}]}}}
    monkeypatch.setattr(page_scout, "st", SimpleNamespace(session_state=state))
    page_scout._on_map_pick("c", nodes, "sc_sel_scout-R1_2", "more", "note")
    assert state[page_scout.POP_KEY] == {"thread": "scout-R1", "rnd": 2, "iid": "W9"}


# ------------------------------------------------------------------ T12 FB-110 filters
def _rows():
    return [{"openalex_id": "W1", "year": 2010, "cited_by_count": 900, "badges": ["seminal"], "abstract": "x",
             "tier_tier": 1, "on_topic": True, "title": "A classic"},
            {"openalex_id": "W2", "year": 2025, "cited_by_count": 3, "badges": ["recent"], "abstract": "",
             "tier_tier": 2, "on_topic": True, "title": "A literature review of things", "type": "review"},
            {"openalex_id": "W3", "year": 2022, "cited_by_count": 40, "badges": [], "abstract": "y",
             "tier_tier": 3, "on_topic": False, "title": "Off topic"}]


def test_t12_apply_filters():
    from ui.v2.page_scout import apply_filters
    rows = _rows()
    assert len(apply_filters(rows, {})) == 3
    assert [r["openalex_id"] for r in apply_filters(rows, {"years": (2020, 2026)})] == ["W2", "W3"]
    assert [r["openalex_id"] for r in apply_filters(rows, {"seminal": True})] == ["W1"]
    assert [r["openalex_id"] for r in apply_filters(rows, {"recent": True})] == ["W2"]
    assert [r["openalex_id"] for r in apply_filters(rows, {"abstract": True})] == ["W1", "W3"]
    assert [r["openalex_id"] for r in apply_filters(rows, {"on_topic": True})] == ["W1", "W2"]
    assert [r["openalex_id"] for r in apply_filters(rows, {"tier": 2})] == ["W1", "W2"]
    assert "W2" in [r["openalex_id"] for r in apply_filters(rows, {"review": True})]


def _row_buttons(at):
    return [b for b in at.button if (b.key or "").startswith("sc_open_")]


def test_t12_inline_filters_in_app(scout):
    at = scout()
    thread = at.session_state["sc_thread"]
    assert at.get_by_key("b5_filters")
    assert any("Queries (" in str(p.proto) for p in at.get("popover"))
    bar = at.get_by_key(f"sc_savebar_{thread}_1")
    assert [button.key for button in bar.button] == ["sc_new_search", f"sc_save_{thread}_1"]
    assert bar.button(key="sc_new_search").label == "New conversation"
    assert V2_TEXT[EN]["sc_review_title_main"] not in _all_text(at)
    assert not any((key or "").startswith("sc_draft_more_") for key in _keys(at))
    n = len(_row_buttons(at))
    assert n >= 1
    at.checkbox(key=f"sc_f_seminal_{thread}_1").check().run()
    assert not at.exception, [e.value for e in at.exception]
    after = len(_row_buttons(at))
    assert after <= n
    at.button(key=f"sc_f_reset_{thread}_1").click().run()
    assert len(_row_buttons(at)) == n


# ------------------------------------------------------------------ T13 FB-108 + UX-3 (item 7) translation
class TrAsk:
    def __init__(self):
        self.prompts = []

    def __call__(self, prompt, schema):
        assert schema is sa.Translation
        self.prompts.append(prompt)
        return sa.Translation(motivation="Động lực đã dịch", abstract="Tóm tắt đã dịch")


def test_t13_translate_drafts():
    ask = TrAsk()
    out = sa.translate_drafts("People avoid algorithms.", "We study how users react.", "vi", ask)
    assert out == {"motivation": "Động lực đã dịch", "abstract": "Tóm tắt đã dịch"} and "Vietnamese" in ask.prompts[0]
    sa.translate_drafts("x", "y", "zh-TW", ask)
    assert "Traditional Chinese" in ask.prompts[1]
    assert sa.translate_drafts("x", "y", "en", ask) == {"motivation": "x", "abstract": "y"} and len(ask.prompts) == 2


def test_t13_translate_in_popup(scout, monkeypatch):
    from ui.v2 import page_scout
    ask = TrAsk()
    at = scout(VI)
    monkeypatch.setattr(page_scout, "_ask", lambda on_status=None, grounded=False, task="standard": ask)
    thread = at.session_state["sc_thread"]
    row = next(r for r in at.session_state["sc_values"]["shown"] if r.get("motivation") and r.get("abstract"))
    iid = row["openalex_id"]
    at.session_state["sc_pop"] = {"thread": thread, "rnd": 1, "iid": iid}
    at.run()
    at.button(key=f"sc_tr_{iid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    saved = store.get_translation(iid, "vi")
    assert saved["motivation"] == "Động lực đã dịch" and saved["abstract"] == "Tóm tắt đã dịch"
    assert "Động lực đã dịch" in _all_text(at) and "Tóm tắt đã dịch" in _all_text(at)
    at.button(key=f"sc_tr_off_{iid}").click().run()                         # back to the English text
    assert row["motivation"] in _all_text(at) and row["abstract"] in _all_text(at)


def test_t13_no_translate_button_in_english(scout):
    at = scout(EN)
    thread = at.session_state["sc_thread"]
    row = next(r for r in at.session_state["sc_values"]["shown"] if r.get("motivation"))
    at.session_state["sc_pop"] = {"thread": thread, "rnd": 1, "iid": row["openalex_id"]}
    at.run()
    assert not any((k or "").startswith("sc_tr_") for k in _keys(at))


# ------------------------------------------------------------------ T14 FB-102 CSS
def test_style_t14_help_icon_lime_and_centred():
    css = (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8")
    start = css.index('[class*="st-key-help_"] [data-testid="stPopoverButton"] {')
    rule = css[start:css.index("}", start)]
    assert "width: 32px" in rule and "height: 32px" in rule and "justify-content: center" in rule
    start = css.index('[class*="st-key-help_"] [data-testid="stPopoverButton"] p {')
    pill = css[start:css.index("}", start)]
    assert all(bit in pill for bit in ("width: 24px", "height: 24px", "var(--rez-lime)", "border-radius: 50%"))
    assert ".rez-links" in css


# ------------------------------------------------------------------ T17 FB-112 bubbles
def test_t17_bubbles():
    from ui.v2 import scout_chat as chat
    html = chat.bubbles_html()
    assert "rez-bub-layer" in html and "prefers-reduced-motion" in html and "pointerenter" in html
    assert "z-index: 0" in html and "z-index: 1" in html                      # behind the text
    assert "+1" in html and all(e in html for e in ("❤", "🤣"))
    assert "__rezBubbles" in html                                             # added once per page
    lo, hi = chat.BUBBLE_OPACITY
    assert 0 < lo <= hi <= 0.4 and chat.BUBBLE_MAX <= 8


# ------------------------------------------------------------------ Hân's 4 technical points (05/12)
def _open_pop(at, thread, iid):
    at.session_state["sc_pop"] = {"thread": thread, "rnd": 1, "iid": iid}
    at.run()


def test_p1_popup_does_not_reopen_after_filter_change(scout):
    at = scout()
    thread = at.session_state["sc_thread"]
    first = at.session_state["sc_values"]["shown"][0]["openalex_id"]
    at.button(key=f"sc_open_{first}").click().run()
    at.button(key="sc_pop_keep").click().run()
    assert "sc_pop" not in at.session_state or not at.session_state["sc_pop"]
    at.checkbox(key=f"sc_f_recent_{thread}_1").check().run()                  # another interaction
    assert not at.exception, [e.value for e in at.exception]
    assert not any(b.key == "sc_pop_keep" for b in at.button)                 # no popup came back
    at.checkbox(key=f"sc_f_recent_{thread}_1").uncheck().run()
    at.button(key=f"sc_open_{first}").click().run()
    at.button(key="sc_pop_close").click().run()
    assert not any(b.key == "sc_pop_keep" for b in at.button)


def test_p2_keep_pending_is_temporary_done_is_direct_with_remove(scout):
    at = scout()
    thread = at.session_state["sc_thread"]
    shown = at.session_state["sc_values"]["shown"]
    first, second = shown[0]["openalex_id"], shown[1]["openalex_id"]
    _open_pop(at, thread, first)
    at.button(key="sc_pop_keep").click().run()
    assert store.list_shortlist() == []                                       # pending: only a tick until Save
    at.button(key=f"sc_save_{thread}_1").click().run()
    assert [i["item_id"] for i in store.list_shortlist()] == [first]
    from ui.v2 import page_scout
    at.session_state["sc_chat"] = None
    at.session_state[page_scout.HIST_KEY] = thread
    at.session_state["sc_values"] = None
    at.run()
    _open_pop(at, thread, first)                                              # already in the shortlist
    assert {b.key: b.label for b in at.button}["sc_pop_keep"] == V2_TEXT[EN]["sc_unkeep_btn"]
    at.button(key="sc_pop_keep").click().run()                               # remove from kept
    assert store.list_shortlist() == [] and store.get_item(first)["removed"] == 1
    _open_pop(at, thread, first)
    at.button(key="sc_pop_keep").click().run()                               # keep again: no duplicate row
    _open_pop(at, thread, second)
    at.button(key="sc_pop_keep").click().run()
    items = store.list_shortlist(include_removed=True)
    assert sorted(i["item_id"] for i in items) == sorted([first, second]) and all(not i["removed"] for i in items)


def test_p3_popup_explains_topic_match(scout, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")          # FB-168: a score is shown only with an AI key
    at = scout()
    thread = at.session_state["sc_thread"]
    row = at.session_state["sc_values"]["shown"][0]
    row.update(topic_match=0.15, matched_terms=[], on_topic=False)
    _open_pop(at, thread, row["openalex_id"])
    assert not at.exception, [e.value for e in at.exception]
    assert V2_TEXT[EN]["sc_off_topic_note"] in [w.value for w in at.warning]
    row.update(topic_match=1.0, matched_terms=["algorithm aversion"], on_topic=True)
    at.run()
    assert "algorithm aversion" in _all_text(at) and "Topic match 100%" in _all_text(at)
    assert [w.value for w in at.warning] == [V2_TEXT[EN]["b5_free_notice"]]


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_no_ai_key_says_not_scored_instead_of_a_percentage(scout, monkeypatch, lang):          # FB-168
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    at = scout(lang)
    thread = at.session_state["sc_thread"]
    row = at.session_state["sc_values"]["shown"][0]
    row.update(topic_match=0.0, matched_terms=[], on_topic=False, badges=["off_topic"])
    _open_pop(at, thread, row["openalex_id"])
    assert not at.exception, [e.value for e in at.exception]
    text, label = _all_text(at), V2_TEXT[lang]["sc_not_scored"]
    assert any(m.value == "—" for m in at.markdown)
    assert any(m.proto.help == V2_TEXT[lang]["b5_match_help"] for m in at.markdown)
    assert any(label in c.value and "(" in c.value for c in at.caption)
    assert V2_TEXT[lang]["sc_topic_match"].format(p=0) not in text
    assert V2_TEXT[lang]["sc_off_topic_note"] not in [w.value for w in at.warning]
    assert row["badges"] == ["off_topic"]                                            # the stored row is untouched


def test_p3_old_rows_without_new_fields(scout):
    at = scout()
    thread = at.session_state["sc_thread"]
    row = at.session_state["sc_values"]["shown"][0]
    for k in ("topic_match", "matched_terms", "on_topic"):
        row.pop(k, None)                                                      # a checkpoint from before FB-97
    _open_pop(at, thread, row["openalex_id"])
    assert not at.exception, [e.value for e in at.exception]
    store.ensure_tables()
    cols = {r["name"] for r in store._rows("PRAGMA table_info(scout_runs)")}
    assert "anchor" in cols


def test_p4_translate_error_keeps_popup(scout, monkeypatch):
    from ui.v2 import page_scout

    def broken(prompt, schema):
        raise RuntimeError("429 Too Many Requests")
    at = scout(VI)
    monkeypatch.setattr(page_scout, "_ask", lambda on_status=None, grounded=False, task="standard": broken)
    thread = at.session_state["sc_thread"]
    row = next(r for r in at.session_state["sc_values"]["shown"] if r.get("motivation"))
    _open_pop(at, thread, row["openalex_id"])
    at.button(key=f"sc_tr_{row['openalex_id']}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert "429" in _all_text(at)
    assert any(b.key == "sc_pop_keep" for b in at.button)                     # the popup is still open
    assert store.get_translation(row["openalex_id"], "vi") is None


# ------------------------------------------------------------------ UX-3 (items 2, 3, 4, 8, 11)
def test_ux3_char_limit_tier_picker_and_bubbles():
    from ui.v2 import scout_chat as chat
    assert sa.IDEA_MAX_CHARS == 2000
    assert sa.idea_ok("word " * 250)                                          # > 200 words is allowed within 2000 chars
    assert not sa.idea_ok("a " * 1005)                                        # > 2000 chars rejected
    assert jt.passes(1, 2) and jt.passes(2, 2) and not jt.passes(3, 2) and jt.passes(0, 0)
    assert chat.BUBBLE_RIGHT_PROB == pytest.approx(2 / 3)
    css = (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8")
    assert "st-key-tierpk_" in css and "_stkeep" in css and "_stdis" in css and "line-through" in css


def test_ux3_discard_and_restore_pending_and_history(scout):
    at = scout()
    thread = at.session_state["sc_thread"]
    shown = at.session_state["sc_values"]["shown"]
    first, second = shown[0]["openalex_id"], shown[1]["openalex_id"]
    # pending: Discard marks "✕ ", Restore clears it, Discard again + Save persists to scout_discarded
    at.button(key=f"sc_open_{second}").click().run()
    at.button(key="sc_pop_discard").click().run()
    assert at.button(key=f"sc_open_{second}").label.startswith("✕ ")
    at.button(key=f"sc_open_{second}").click().run()
    assert {b.key for b in at.button} >= {"sc_pop_restore", "sc_pop_close"}
    at.button(key="sc_pop_restore").click().run()
    assert not at.button(key=f"sc_open_{second}").label.startswith("✕ ")
    at.button(key=f"sc_open_{second}").click().run()
    at.button(key="sc_pop_discard").click().run()
    at.button(key=f"sc_open_{first}").click().run()
    at.button(key="sc_pop_keep").click().run()
    at.button(key=f"sc_save_{thread}_1").click().run()
    run_id = store.list_runs()[0]["run_id"]
    assert store.list_discarded(run_id) == {second}
    # history: Discard / Restore writes directly to scout_discarded
    from ui.v2 import page_scout
    at.session_state["sc_chat"] = None
    at.session_state[page_scout.HIST_KEY] = thread
    at.session_state["sc_values"] = None
    at.run()
    assert at.button(key=f"sc_open_{second}").label.startswith("✕ ")
    at.button(key=f"sc_open_{second}").click().run()
    at.button(key="sc_pop_restore").click().run()
    assert store.list_discarded(run_id) == set()


@pytest.mark.parametrize("language", LANG_NAMES)
def test_popup_drafts_one_paper_and_persists_it(scout, monkeypatch, language):
    from ui.v2 import page_scout

    at = scout(language)
    values = at.session_state["sc_values"]
    selected, other = values["shown"][:2]
    selected["motivation"] = other["motivation"] = ""
    at.session_state["sc_values"] = values
    iid = selected["openalex_id"]
    calls = []
    motivation = (
        "Hiring teams increasingly use recommendations from algorithms to screen applicants, but people may "
        "hesitate to follow those recommendations. We know little about how this hesitation shapes decisions "
        "in hiring contexts, so the study examines when decision makers accept or reject algorithmic advice."
    )

    def ask(prompt, schema):
        assert schema is sa.Drafts
        calls.append(prompt)
        return sa.Drafts(items=[{"id": iid, "motivation": motivation},
                                {"id": other["openalex_id"], "motivation": "Unrequested paper"}])

    monkeypatch.setattr(page_scout, "_ask", lambda **kwargs: ask)
    at.button(key=f"sc_open_{iid}").click().run()
    button = at.button(key=f"sc_draft_one_{iid}")
    assert button.label == V2_TEXT[language]["sc_draft_motivation"]
    button.click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["sc_pop"]["iid"] == iid
    assert motivation in _all_text(at)
    assert store.get_drafts(values["run_id"]) == {iid: {"motivation": motivation, "rq": ""}}
    assert len(calls) == 1 and f"[{iid}]" in calls[0] and f"[{other['openalex_id']}]" not in calls[0]
    assert "45–70 words" in calls[0]
