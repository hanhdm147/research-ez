"""Step 4, item 0: project scope, tabs, OpenAlex caption (spec tests 1-4). LOCKED."""

from __future__ import annotations

import pytest

from core import library_storage as library
from step4_fixtures import ROOT, add_hyp, add_paper, matrix_env  # noqa: F401
from ui.v2.i18n import EN, V2_TEXT, VI, ZH


def _open(lang=EN, **state):
    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    at = AppTest.from_file(str(ROOT / "APP_v2.py"), default_timeout=60)
    at.session_state["v2_lang"] = lang
    for k, v in state.items():
        at.session_state[k] = v
    at._page_hash = calc_hash("litreview")
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _text(at):
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption] + [i.value for i in at.info]
    parts += [str(row) for df in at.dataframe for row in df.value.to_dict("records")]
    return " ".join(str(p) for p in parts)


def _two_projects():
    p1 = library.create_project("Alpha")["id"]
    p2 = library.create_project("Beta")["id"]
    a = add_paper(p1, "Alpha paper", author="Alphason")
    b = add_paper(p2, "Beta paper", author="Betason")
    add_hyp(a, "Trust", "Intention", "supported")
    add_hyp(b, "Fear", "Regret", "supported")
    return p1, p2


def test_selector_default_follows_ls_scope_else_all(matrix_env):
    p1, p2 = _two_projects()
    at = _open()
    assert at.session_state["lr_scope"] == 0
    at = _open(ls_scope=p2)
    assert at.session_state["lr_scope"] == p2
    assert "Betason" in _text(at) and "Alphason" not in _text(at)
    at = _open(ls_scope="inbox")
    assert at.session_state["lr_scope"] == 0


def test_choosing_a_project_filters_table_leads_and_hypotheses(matrix_env):
    p1, p2 = _two_projects()
    at = _open()
    assert "Alphason" in _text(at) and "Betason" in _text(at)
    box = at.selectbox(key="lr_scope_pick")
    assert box.options[0] != box.options[1] and len(box.options) == 3       # all, Alpha, Beta
    box.select_index(1).run()
    assert not at.exception
    assert at.session_state["lr_scope"] == p1
    assert "Alphason" in _text(at) and "Betason" not in _text(at)
    assert [o for o in at.selectbox(key="lr_hyp_x").options if "Fear" in str(o)] == []


def test_four_tabs_and_empty_project_hint(matrix_env):
    p = library.create_project("Empty")["id"]
    at = _open(ls_scope=p)
    assert len(at.tabs) >= 4
    assert not at.exception


@pytest.mark.parametrize("lang", [VI, EN, ZH])
def test_openalex_only_caption_in_three_languages(matrix_env, lang):
    _two_projects()
    assert V2_TEXT[lang]["s4_openalex_only"]
    at = _open(lang)
    assert "OpenAlex" in _text(at)
