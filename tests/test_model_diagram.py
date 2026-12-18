"""Tests for the research-model drawing (core/model_diagram.py, ui/model_view.py) and the shared
language of the classic and the new interface. No API call; made-up data in a temporary database.

Run from the project root:
    python -m pytest tests/test_model_diagram.py -q
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from core.model_diagram import COLORS, build_model, select_rows, short_name  # noqa: E402

BASE = dict(structural_role="direct", is_main_or_robustness="main", approved=1, mediator=None, moderator=None)


def row(iv, dv, form="linear_positive", h="H1", **kw):
    return dict(BASE, iv=iv, dv=dv, functional_form=form, hypothesis_id=h, **kw)


# ------------------------------------------------------------ core/model_diagram.py
def test_direct_paths_like_a_survey_model():
    rows = [row("Travel planning", "Value co-creation", h="H1a"),
            row("Travel companion", "Value co-creation", "not_significant", h="H1b"),
            row("Value co-destruction", "Behavioural intentions", "linear_negative", h="H4")]
    dot, n = build_model(rows)
    assert n == 3
    assert dot.startswith("digraph") and "rankdir=LR" in dot
    assert 'label="H1a"' in dot and 'label="H4"' in dot
    assert COLORS["linear_positive"] in dot and COLORS["linear_negative"] in dot
    assert 'style="dashed"' in dot                         # the not-significant arrow
    assert dot.count("->") == 3


def test_filters_robustness_unapproved_and_na_labels():
    rows = [row("A", "B", h="NA"), row("A", "C", is_main_or_robustness="robustness"),
            row("A", "D", approved=0), row("", "E")]
    assert [r["dv"] for r in select_rows(rows)] == ["B"]
    assert [r["dv"] for r in select_rows(rows, approved_only=False)] == ["B", "D"]
    dot, n = build_model(rows)
    assert n == 1 and "label=" not in dot.split("->")[1]   # 'NA' is not written on the arrow


def test_mediation_and_moderation():
    rows = [row("Experience type (utilitarian vs hedonic)", "Help-seeking", structural_role="mediation",
                mediator="Outcome focus (3-item scale, 1-7)", h="H2"),
            row("Experience type (utilitarian vs hedonic)", "Help-seeking", structural_role="moderation",
                moderator="Help provider type (human vs robot)", h="H3")]
    dot, n = build_model(rows)
    assert '"Outcome focus"' in dot and "3-item" not in dot          # mediator / moderator: short name
    assert "Help provider\\ntype" in dot or '"Help provider type"' in dot
    assert "Experience type" in dot and "utilitarian vs" in dot      # an IV keeps its levels
    assert "shape=point" not in dot and n == 3   # compact: dotted legs iv->med, med->dv, one moderator arrow
    assert 'label="H2"' not in dot                 # an indirect path does not label the legs (FB-01)
    dot, n = build_model(rows, compact=False)
    assert "shape=point" in dot                                      # full view: moderation junction
    assert n == 4   # iv->med, med->dv, iv->junction->dv, moderator->junction


def test_indirect_labels_stay_off_direct_edges_and_moderators_are_grouped():
    from core.model_diagram import compact_labels, model_notes
    rows = [row("A", "M", h="H1"), row("M", "Y", h="H2"),
            row("A", "Y", structural_role="mediation", mediator="M (3 items)", h="H3")]
    rows += [row(x, "BI", h=f"H{i}") for i, x in enumerate(("PE", "EE", "SI"), start=4)]
    rows += [row(x, "BI", "not_significant", structural_role="moderation", moderator="PI (Likert)", h=f"H7{c}")
             for x, c in zip(("PE", "EE", "SI"), "abc")]
    dot, n = build_model(rows)
    assert 'label="H2"' in dot and "H3" not in dot   # M -> Y shows only its own direct hypothesis
    assert dot.count('"PI"') == 1 and 'label="H7a–c"' in dot and n == 2 + 3 + 1
    notes = model_notes(rows)
    assert notes["indirect"] == [{"h": "H3", "x": "A", "m": "M", "y": "Y", "form": "linear_positive"}]
    assert notes["moderation"][0]["moderator"] == "PI" and len(notes["moderation"][0]["targets"]) == 3
    assert compact_labels(["H7a", "H7b", "H7c", "H8", "H9a", "H9c"]) == "H7a–c, H8, H9a, H9c"


def test_mixed_results_and_repeated_rows():
    rows = [row("A", "B", h="H1", study_id="Study 1"), row("A", "B", "not_significant", h="H1", study_id="Study 2"),
            row("A", "B", h="H1")]
    dot, n = build_model(rows)
    assert n == 1 and COLORS["mixed"] in dot and dot.count('label="H1"') == 1


def test_names_are_safe_dot_text():
    assert short_name("Trust (4-item scale)") == "Trust" and short_name("(only brackets)") == "(only brackets)"
    dot, n = build_model([row('The "best" \\ choice', "Y")])
    assert n == 1 and '\\"best\\"' in dot and "\\ choice" not in dot


def test_empty():
    dot, n = build_model([])
    assert n == 0 and dot.startswith("digraph")


# ------------------------------------------------------------ ui/classic_tools.py and streamlit_app.py
def _texts(at):
    return [m.value for m in at.markdown]


def test_classic_review_tab_draws_the_model():
    from streamlit.testing.v1 import AppTest
    import core.db as db
    import test_review_tab as rt
    rt.make_db()
    try:
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
        assert not at.exception, [e.value for e in at.exception]
        assert any("Research model" in v for v in _texts(at))
        assert len(at.get("graphviz_chart")) == 1
        at.toggle(key="rev_model_only_ok").set_value(True).run()      # nothing approved yet
        assert not at.exception and len(at.get("graphviz_chart")) == 0
        assert any("Chưa có dòng nào để vẽ" in i.value for i in at.info)
        for i, word in ((1, "drawn from the extracted rows"), (2, "研究模型")):
            at.radio(key="classic_lang").set_value(list(at.radio(key="classic_lang").options)[i]).run()
            assert not at.exception and any(word in v for v in _texts(at))
            assert at.session_state["v2_lang"] == list(at.radio(key="classic_lang").options)[i]  # shared language
    finally:
        db.DB_PATH = str(ROOT / "research_gap.db")


def test_classic_bar_starts_from_the_new_interface_language():
    from streamlit.testing.v1 import AppTest
    import core.db as db
    import test_review_tab as rt
    from ui.v2.i18n import EN
    rt.make_db()
    try:
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90)
        at.session_state["v2_lang"] = EN
        at.run()
        assert not at.exception and at.radio(key="classic_lang").value == EN
    finally:
        db.DB_PATH = str(ROOT / "research_gap.db")
