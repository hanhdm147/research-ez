import pytest
from streamlit.testing.v1 import AppTest

from core import library_storage, matrix_tools, reader_matrix_store
from test_matrix_tools import matrix_db  # noqa: F401
from ui.v2.i18n import EN, VI, ZH
from ui.v2.i18n_studio import STUDIO_TEXT


def test_matrix_studio_workflow(matrix_db):
    project, table, (theory, _) = matrix_db
    scope = f"ms_matrix_{table}"
    at = AppTest.from_file("../APP_v2.py", default_timeout=30)
    at.session_state["v2_lang"] = EN
    at.run()
    at.button(key="stepper_matrix_studio").click().run()
    assert not at.exception
    at.selectbox(key="ms_project").select(project).run()
    assert at.selectbox(key=f"ms_table_{project}").value == table
    assert not at.exception
    at.button_group(key=f"{scope}_health_{EN}").set_value(["variants"]).run()
    assert len(at.dataframe[0].value) == 2
    at.toggle(key=f"{scope}_starred").set_value(True).run()
    assert len(at.dataframe[0].value) == 1
    at.text_input(key=f"{scope}_find").set_value("Trust")
    at.text_input(key=f"{scope}_replacement").set_value("Confidence")
    at.button(key=f"{scope}_preview").click().run()
    assert at.dataframe[1].value.iloc[0]["Before"] == "Trust"
    assert at.dataframe[1].value.iloc[0]["After"] == "Confidence"
    at.button(key=f"{scope}_apply").click().run()
    assert matrix_tools.can_undo(table)
    _, rows, _ = matrix_tools.load_matrix(project, table)
    assert next(row for row in rows if row["item_id"] == "a")["cells"][theory]["content"] == "Confidence"
    at.button(key=f"{scope}_undo").click().run()
    assert "Trust" in at.dataframe[0].value.iloc[0]["Theory"]
    assert not matrix_tools.can_undo(table)
    at.button_group(key=f"{scope}_method_{EN}").set_value("harmonize").run()
    at.multiselect(key=f"{scope}_harm_values_{theory}").set_value(["Trust"])
    at.text_input(key=f"{scope}_standard").set_value("Trust theory")
    at.button(key=f"{scope}_preview").click().run()
    assert at.dataframe[1].value.iloc[0]["After"] == "Trust theory"
    for language in (VI, ZH, EN):
        at.button_group(key="v2_lang_pick").set_value(language).run()
        assert not at.exception
        labels = {item.proto.label for item in at.get("download_button")}
        expected = {STUDIO_TEXT[language][f"ms_{key}"] for key in
                    ("xlsx", "csv", "prompt", "markdown", "bib", "ris", "json")}
        assert labels == expected
        navigation = {link.label for link in at.sidebar.button}
        assert STUDIO_TEXT[language]["nav_matrix_studio"] in navigation


def test_filter_choice_survives_a_language_change(matrix_db):
    project, table, _ = matrix_db
    scope = f"ms_matrix_{table}"
    at = AppTest.from_file("../APP_v2.py", default_timeout=30)
    at.session_state["v2_lang"] = EN
    at.run()
    at.button(key="stepper_matrix_studio").click().run()
    at.selectbox(key="ms_project").select(project).run()
    at.selectbox(key=f"{scope}_page_mode_{EN}").set_value("hidden").run()
    at.button_group(key="v2_lang_pick").set_value(VI).run()
    assert not at.exception
    assert at.selectbox(key=f"{scope}_page_mode_{VI}").value == "hidden"


def test_chips_and_method_survive_a_language_change_and_apply_clears_harmonize(matrix_db):
    project, table, (theory, _) = matrix_db
    scope = f"ms_matrix_{table}"
    at = AppTest.from_file("../APP_v2.py", default_timeout=30)
    at.session_state["v2_lang"] = EN
    at.run()
    at.button(key="stepper_matrix_studio").click().run()
    at.selectbox(key="ms_project").select(project).run()
    at.button_group(key=f"{scope}_health_{EN}").set_value(["variants"]).run()
    at.button_group(key=f"{scope}_method_{EN}").set_value("harmonize").run()
    at.button_group(key="v2_lang_pick").set_value(VI).run()
    assert not at.exception
    assert at.session_state[f"{scope}_health"] == ["variants"]
    assert at.session_state[f"{scope}_method"] == "harmonize"
    at.multiselect(key=f"{scope}_harm_values_{theory}").set_value(["Trust"])
    at.text_input(key=f"{scope}_standard").set_value("Trust theory")
    at.button(key=f"{scope}_preview").click().run()
    at.button(key=f"{scope}_apply").click().run()
    assert not at.exception
    # M-09: the variants are merged, so no row is left: the no-match card replaces the grid and Edit tools
    assert len(at.dataframe) == 0
    assert not at.get("expander")
    assert any(STUDIO_TEXT[VI]["ms_empty_no_match"] in item.value for item in at.markdown)
    at.button_group(key=f"{scope}_health_{VI}").set_value([]).run()
    assert at.multiselect(key=f"{scope}_harm_values_{theory}").value == []
    assert at.text_input(key=f"{scope}_standard").value == ""


def test_grid_shows_only_the_chosen_columns_and_the_page_has_help(matrix_db):
    project, table, (theory, _) = matrix_db
    at = AppTest.from_file("../APP_v2.py", default_timeout=30)
    at.session_state["v2_lang"] = ZH
    at.run()
    at.button(key="stepper_matrix_studio").click().run()
    at.selectbox(key="ms_project").select(project).run()
    at.multiselect(key=f"ms_matrix_{table}_export_columns").set_value([theory]).run()
    assert not at.exception
    assert list(at.dataframe[0].value.columns) == [STUDIO_TEXT[ZH]["ms_check"], STUDIO_TEXT[ZH]["ms_citekey"],
                                                   STUDIO_TEXT[ZH]["ms_title"], "Theory"]
    first_line = STUDIO_TEXT[ZH]["help_page_matrix_studio"].splitlines()[0]
    assert any(first_line in item.value for item in at.markdown)


# ---------- Batch 1 (M-01, M-02, M-03, M-04, M-07, M-09): every test runs in VI, EN and zh-TW ----------
LANGUAGES = pytest.mark.parametrize("language", [VI, EN, ZH])


def _open(project, language):
    at = AppTest.from_file("../APP_v2.py", default_timeout=30)
    at.session_state["v2_lang"] = language
    at.run()
    at.button(key="stepper_matrix_studio").click().run()
    at.selectbox(key="ms_project").select(project).run()
    assert not at.exception
    return at


def _popover(at, label):
    return next(block.proto.popover for block in at.get("popover") if block.proto.popover.label == label)


def _keys(node):
    """Every element key under a node of the app tree (containers included)."""
    keys = {getattr(node, "key", None)}
    for child in getattr(node, "children", {}).values():
        keys |= _keys(child)
    return keys


def _check_by_citekey(at, text):
    grid = at.dataframe[0].value
    return dict(zip(grid[text["ms_citekey"]], grid[text["ms_check"]]))


@LANGUAGES
def test_m01_stepper_and_one_toolbar_with_undo_and_export(matrix_db, language):
    project, table, _ = matrix_db
    at = _open(project, language)
    text = STUDIO_TEXT[language]
    steppers = [button.key for button in at.button if button.key and button.key.startswith("stepper_")]
    assert steppers == ["stepper_scout", "stepper_scout_library", "stepper_reader", "stepper_matrix_studio"]
    assert at.button(key=f"ms_matrix_{table}_undo").proto.label == text["ms_undo"]
    assert not _popover(at, text["ms_export_btn"]).disabled
    assert {"ms_toolbar", "ms_filter_row", "ms_grid_card"} <= _keys(at.main)


@LANGUAGES
def test_m02_chips_count_cells_and_filter_rows(matrix_db, language):
    project, table, _ = matrix_db
    scope = f"ms_matrix_{table}"
    at = _open(project, language)
    text = STUDIO_TEXT[language]
    chips = at.button_group(key=f"{scope}_health_{language}")
    assert chips.options == [text["ms_chip_empty"].format(n=1), text["ms_chip_unreferenced"].format(n=1),
                             text["ms_chip_variants"].format(n=2)]
    assert text["ms_row_count"].format(n=2, total=2) in [caption.value for caption in at.caption]
    at.button_group(key=f"{scope}_health_{language}").set_value(["empty"]).run()
    assert len(at.dataframe[0].value) == 1
    assert text["ms_row_count"].format(n=1, total=2) in [caption.value for caption in at.caption]
    at.button_group(key=f"{scope}_health_{language}").set_value(["empty", "variants"]).run()
    assert len(at.dataframe[0].value) == 2


@LANGUAGES
def test_m03_check_column_reads_issues_and_updates_after_an_edit(matrix_db, language):
    project, table, _ = matrix_db
    scope = f"ms_matrix_{table}"
    at = _open(project, language)
    text = STUDIO_TEXT[language]
    checks = _check_by_citekey(at, text)
    assert checks["Nguyen2024"] == "⚠ " + text["ms_check_variants"].format(n=1)
    assert checks["Nguyen2024b"] == "⚠ " + " · ".join([text["ms_check_empty"].format(n=1),
                                                       text["ms_check_unreferenced"].format(n=1),
                                                       text["ms_check_variants"].format(n=1)])
    assert list(at.dataframe[0].value.columns)[:2] == [text["ms_check"], text["ms_citekey"]]
    config = at.dataframe[0].proto.columns.replace(" ", "")
    assert '"disabled":true' in config and '"pinned":true' in config
    at.text_input(key=f"{scope}_find").set_value("trust")
    at.text_input(key=f"{scope}_replacement").set_value("Trust")
    at.checkbox(key=f"{scope}_case").check()
    at.button(key=f"{scope}_preview").click().run()
    at.button(key=f"{scope}_apply").click().run()
    assert not at.exception
    assert _check_by_citekey(at, text)["Nguyen2024"] == text["ms_check_ok"]


@LANGUAGES
def test_m04_no_sticky_export_bar_and_exports_in_the_toolbar(matrix_db, language):
    project, _, _ = matrix_db
    at = _open(project, language)
    text = STUDIO_TEXT[language]
    assert "ms_export_bar" not in _keys(at.main)
    assert {item.proto.label for item in at.get("download_button")} == {
        text[f"ms_{key}"] for key in ("xlsx", "csv", "prompt", "markdown", "bib", "ris", "json")}


@LANGUAGES
def test_m07_more_filters_label_counts_the_active_filters(matrix_db, language):
    project, table, _ = matrix_db
    scope = f"ms_matrix_{table}"
    at = _open(project, language)
    text = STUDIO_TEXT[language]
    assert _popover(at, text["ms_more_filters"])
    at.toggle(key=f"{scope}_starred").set_value(True).run()
    assert _popover(at, text["ms_more_filters_n"].format(n=1))
    at.selectbox(key=f"{scope}_sort_{language}").set_value("title").run()
    assert _popover(at, text["ms_more_filters_n"].format(n=2))
    assert len(at.dataframe[0].value) == 1


@LANGUAGES
def test_m09_no_match_card_and_clear_filters(matrix_db, language):
    project, table, _ = matrix_db
    scope = f"ms_matrix_{table}"
    at = _open(project, language)
    text = STUDIO_TEXT[language]
    at.text_input(key=f"{scope}_search").set_value("no such paper").run()
    assert not at.exception
    assert len(at.dataframe) == 0
    assert any(text["ms_empty_no_match"] in item.value for item in at.markdown)
    assert _popover(at, text["ms_export_btn"]).disabled
    assert not at.get("expander")
    at.button(key="ms_empty_clear_filters").click().run()
    assert not at.exception
    assert len(at.dataframe[0].value) == 2
    assert at.text_input(key=f"{scope}_search").value == ""


@LANGUAGES
def test_m09_project_without_table_and_table_without_papers(matrix_db, language):
    first = next(project["id"] for project in library_storage.list_projects() if project["name"] == "First project")
    at = _open(first, language)
    text = STUDIO_TEXT[language]
    assert not at.exception
    assert len(at.dataframe) == 0
    assert any(text["ms_empty_no_table"] in item.value for item in at.markdown)
    assert _popover(at, text["ms_export_btn"]).disabled
    reader_matrix_store.create_matrix_table(first, "Empty", [{"name": "Theory"}])
    at.run()
    assert not at.exception
    assert len(at.dataframe) == 0
    assert any(text["ms_empty_no_papers"] in item.value for item in at.markdown)
    assert _popover(at, text["ms_export_btn"]).disabled
