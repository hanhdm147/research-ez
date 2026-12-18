import pytest
from streamlit.testing.v1 import AppTest

from core import library_storage, matrix_tools, reader_matrix_store
from test_matrix_tools import matrix_db  # noqa: F401
from ui.v2.i18n import EN, VI, ZH
from ui.v2.i18n_studio import STUDIO_TEXT

FORMATS = ("xlsx", "csv", "prompt", "markdown", "bib", "ris", "json")


def test_matrix_studio_workflow(matrix_db):
    project, table, (theory, _) = matrix_db
    scope = f"ms_matrix_{table}"
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30)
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
    at.button(key="ms_edit_tools").click().run()   # M-05: the edit tools are in a dialog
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
    at.button(key="ms_edit_tools").click().run()
    at.button_group(key=f"{scope}_method_{EN}").set_value("harmonize").run()
    at.multiselect(key=f"{scope}_harm_values_{theory}").set_value(["Trust"])
    at.text_input(key=f"{scope}_standard").set_value("Trust theory")
    at.button(key=f"{scope}_preview").click().run()
    assert at.dataframe[1].value.iloc[0]["After"] == "Trust theory"
    at.button(key="ms_export").click().run()   # M-06: one download button per format in the Export dialog
    for language in (VI, ZH, EN):
        at.button_group(key="v2_lang_pick").set_value(language).run()
        assert not at.exception
        labels = set()
        for key in FORMATS:
            at.radio(key=f"{scope}_export_format_{language}").set_value(key).run()
            labels |= {item.proto.label for item in at.get("download_button")}
        text = STUDIO_TEXT[language]
        expected = {text["ms_download_n_one"].format(format=text[f"ms_fmt_{key}"], n=1) for key in FORMATS}
        assert labels == expected
        navigation = {link.label for link in at.sidebar.button}
        assert STUDIO_TEXT[language]["nav_matrix_studio"] in navigation


def test_filter_choice_survives_a_language_change(matrix_db):
    project, table, _ = matrix_db
    scope = f"ms_matrix_{table}"
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30)
    at.session_state["v2_lang"] = EN
    at.run()
    at.button(key="stepper_matrix_studio").click().run()
    at.selectbox(key="ms_project").select(project).run()
    at.button(key="ms_export").click().run()
    at.selectbox(key=f"{scope}_page_mode_{EN}").set_value("hidden").run()
    at.button_group(key="v2_lang_pick").set_value(VI).run()
    assert not at.exception
    assert at.selectbox(key=f"{scope}_page_mode_{VI}").value == "hidden"


def test_chips_and_method_survive_a_language_change_and_apply_clears_harmonize(matrix_db):
    project, table, (theory, _) = matrix_db
    scope = f"ms_matrix_{table}"
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30)
    at.session_state["v2_lang"] = EN
    at.run()
    at.button(key="stepper_matrix_studio").click().run()
    at.selectbox(key="ms_project").select(project).run()
    at.button_group(key=f"{scope}_health_{EN}").set_value(["variants"]).run()
    at.button(key="ms_edit_tools").click().run()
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
    at.button(key="ms_edit_tools").click().run()
    assert at.session_state[f"{scope}_method"] == "harmonize"
    assert at.multiselect(key=f"{scope}_harm_values_{theory}").value == []
    assert at.text_input(key=f"{scope}_standard").value == ""


def test_grid_shows_only_the_chosen_columns_and_the_page_has_help(matrix_db):
    project, table, (theory, _) = matrix_db
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30)
    at.session_state["v2_lang"] = ZH
    at.run()
    at.button(key="stepper_matrix_studio").click().run()
    at.selectbox(key="ms_project").select(project).run()
    at.button(key="ms_export").click().run()
    at.multiselect(key=f"ms_matrix_{table}_export_columns").set_value([theory]).run()
    assert not at.exception
    assert list(at.dataframe[0].value.columns) == [STUDIO_TEXT[ZH]["ms_check"], STUDIO_TEXT[ZH]["ms_citekey"],
                                                   STUDIO_TEXT[ZH]["ms_title"], "Theory"]
    first_line = STUDIO_TEXT[ZH]["help_page_matrix_studio"].splitlines()[0]
    assert any(first_line in item.value for item in at.markdown)


# ---------- Batch 1 (M-01, M-02, M-03, M-04, M-07, M-09): every test runs in VI, EN and zh-TW ----------
LANGUAGES = pytest.mark.parametrize("language", [VI, EN, ZH])


def _open(project, language):
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30)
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
    assert at.button(key="ms_export").proto.label == text["ms_export_btn"]
    assert not at.button(key="ms_export").disabled
    assert {"b7_toolbar_matrix", "ms_filter_row", "ms_grid_card"} <= _keys(at.main)


@LANGUAGES
def test_m02_chips_count_cells_and_filter_rows(matrix_db, language):
    project, table, _ = matrix_db
    scope = f"ms_matrix_{table}"
    at = _open(project, language)
    text = STUDIO_TEXT[language]
    chips = at.button_group(key=f"{scope}_health_{language}")
    assert chips.options == [text["ms_chip_empty_one"].format(n=1), text["ms_chip_unreferenced"].format(n=1),
                             text["ms_chip_variants"].format(n=2), text["ms_chip_flagged"].format(n=0)]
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
    assert checks["Nguyen2024"] == "⚠ " + text["ms_check_variants_one"].format(n=1)
    assert checks["Nguyen2024b"] == "⚠ " + " · ".join([text["ms_check_empty"].format(n=1),
                                                       text["ms_check_unreferenced"].format(n=1),
                                                       text["ms_check_variants_one"].format(n=1)])
    assert list(at.dataframe[0].value.columns)[:2] == [text["ms_check"], text["ms_citekey"]]
    config = at.dataframe[0].proto.columns.replace(" ", "")
    assert '"disabled":true' in config and '"pinned":true' in config
    at.button(key="ms_edit_tools").click().run()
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
    # M-06: no download button on the page itself; the Export dialog holds exactly one
    assert not at.get("download_button")
    at.button(key="ms_export").click().run()
    assert [item.proto.label for item in at.get("download_button")] == [
        text["ms_download_n"].format(format=text["ms_fmt_xlsx"], n=2)]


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
    assert at.button(key="ms_export").disabled and at.button(key="ms_edit_tools").disabled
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
    assert at.button(key="ms_export").disabled and at.button(key="ms_edit_tools").disabled
    reader_matrix_store.create_matrix_table(first, "Empty", [{"name": "Theory"}])
    at.run()
    assert not at.exception
    assert len(at.dataframe) == 0
    assert any(text["ms_empty_no_papers"] in item.value for item in at.markdown)
    assert at.button(key="ms_export").disabled and at.button(key="ms_edit_tools").disabled


# ---------- Batch 2 (M-05, M-06 and two small fixes): every test runs in VI, EN and zh-TW ----------
@pytest.fixture
def downloads(monkeypatch):
    """Record what each st.download_button receives (the file bytes are not readable from AppTest)."""
    import streamlit as st

    seen = []
    original = st.download_button

    def record(label, data, file_name=None, mime=None, **kwargs):
        seen.append((label, data, file_name, mime))
        return original(label, data, file_name, mime, **kwargs)

    monkeypatch.setattr(st, "download_button", record)
    return seen


def _download(at, downloads):
    """The single download button of the latest run: (label, data, file name, mime)."""
    assert len(at.get("download_button")) == 1
    assert downloads[-1][0] == at.get("download_button")[0].proto.label
    return downloads[-1]


def _has_key(at, key):
    """True when an element or container with this key is drawn anywhere, dialogs included."""
    try:
        at.get_by_key(key)
    except KeyError:
        return False
    return True


@LANGUAGES
def test_m05_edit_tools_dialog_preview_apply_toast_and_undo(matrix_db, language):
    project, table, (theory, _) = matrix_db
    scope = f"ms_matrix_{table}"
    at = _open(project, language)
    text = STUDIO_TEXT[language]
    # the toolbar holds Edit tools, Undo and Export; the old expander under the grid is gone
    assert at.button(key="ms_edit_tools").proto.label == text["ms_tools"]
    assert not at.get("expander") and not _has_key(at, f"{scope}_find")
    at.button(key="ms_edit_tools").click().run()
    assert not at.exception
    apply = at.button(key=f"{scope}_apply")
    assert apply.disabled and apply.proto.label == text["ms_apply"]
    at.text_input(key=f"{scope}_find").set_value("trust")
    at.text_input(key=f"{scope}_replacement").set_value("Belief").run()
    assert at.button(key=f"{scope}_apply").disabled          # inputs changed, no Preview yet
    at.button(key=f"{scope}_preview").click().run()
    apply = at.button(key=f"{scope}_apply")
    assert not apply.disabled and apply.proto.label == text["ms_apply_n"].format(n=2)
    assert any(text["ms_will_change"].format(n=2) in item.value for item in at.markdown)
    assert list(at.dataframe[1].value[text["ms_after"]]) == ["Belief", "Belief"]
    at.text_input(key=f"{scope}_replacement").set_value("Faith").run()
    assert at.button(key=f"{scope}_apply").disabled          # the preview no longer matches the inputs
    assert at.button(key=f"{scope}_apply").proto.label == text["ms_apply"]
    at.button(key=f"{scope}_preview").click().run()
    at.button(key=f"{scope}_apply").click().run()
    assert not at.exception
    # Apply closes the dialog and confirms with a toast; Undo stays in the toolbar
    assert not _has_key(at, f"{scope}_find") and not _has_key(at, f"{scope}_apply")
    assert [toast.value for toast in at.toast] == [text["ms_applied"].format(n=2, column="Theory")]
    assert list(at.dataframe[0].value["Theory"].str.split(" \\(").str[0]) == ["Faith", "Faith"]
    at.button(key=f"{scope}_undo").click().run()
    _, rows, _ = matrix_tools.load_matrix(project, table)
    assert {row["item_id"]: row["cells"][theory]["content"] for row in rows} == {"a": "Trust", "b": "trust"}
    assert not at.toast


@LANGUAGES
def test_m05_m06_one_dialog_per_run_and_cancel_close(matrix_db, language):
    project, table, _ = matrix_db
    scope = f"ms_matrix_{table}"
    at = _open(project, language)
    at.button(key="ms_edit_tools").click().run()
    assert _has_key(at, "ms_edit_footer") and not _has_key(at, "ms_export_dialog")
    at.button(key="ms_export").click().run()
    assert _has_key(at, "ms_export_dialog") and not _has_key(at, "ms_edit_footer")
    assert not _has_key(at, f"{scope}_find")
    at.button(key="ms_edit_tools").click().run()
    assert _has_key(at, "ms_edit_footer") and not _has_key(at, "ms_export_dialog")
    at.button(key="ms_edit_cancel").click().run()
    assert not _has_key(at, "ms_edit_footer") and not _has_key(at, "ms_export_dialog")
    at.button(key="ms_export").click().run()
    at.button(key="ms_export_close").click().run()
    assert not at.exception
    assert not _has_key(at, "ms_export_dialog") and not at.get("download_button")


@LANGUAGES
def test_m06_export_dialog_formats_scope_warning_and_one_download(matrix_db, language, downloads):
    from core import framing, matrix_export

    project, table, (theory, method) = matrix_db
    scope = f"ms_matrix_{table}"
    at = _open(project, language)
    text = STUDIO_TEXT[language]
    at.button(key="ms_export").click().run()
    assert not at.exception
    formats = at.radio(key=f"{scope}_export_format_{language}")
    assert formats.options == [text[f"ms_fmt_{key}"] for key in FORMATS]
    assert list(formats.proto.captions) == [text[f"ms_fmt_{key}_cap"] for key in FORMATS]
    assert at.radio(key=f"{scope}_export_scope_{language}").options == [
        text["ms_scope_all"].format(n=2), text["ms_scope_filtered"].format(n=2)]
    # one empty cell (paper b, Method) and one cell without a page number (paper b, Theory): warn, do not block
    assert [item.value for item in at.warning] == [text["ms_export_warn_both_one_m_one"].format(n=1, m=1)]
    label, _, file_name, _ = _download(at, downloads)
    assert label == text["ms_download_n"].format(format=text["ms_fmt_xlsx"], n=2)
    stem = framing.safe_name("Evidence", fallback="matrix")
    assert file_name == f"{stem}.xlsx"
    assert not at.get("download_button")[0].proto.disabled
    at.multiselect(key=f"{scope}_export_columns").set_value([theory]).run()
    assert [item.value for item in at.warning] == []
    at.multiselect(key=f"{scope}_export_columns").set_value([method]).run()
    assert [item.value for item in at.warning] == [text["ms_export_warn_empty_one"].format(n=1)]
    # the same CSV as a direct export of both papers and the chosen column
    at.radio(key=f"{scope}_export_format_{language}").set_value("csv").run()
    label, data, file_name, mime = _download(at, downloads)
    assert label == text["ms_download_n"].format(format=text["ms_fmt_csv"], n=2)
    assert (file_name, mime) == (f"{stem}.csv", "text/csv")
    _, rows, _ = matrix_tools.load_matrix(project, table)
    columns = [column for column in reader_matrix_store.get_matrix_table(table)["columns"] if column["id"] == method]
    labels = {key: text[f"ms_{key}"] for key in (
        "title", "authors", "year", "journal", "doi", "citekey", "page_refs", "sheet_matrix", "sheet_meta",
        "prompt_title", "prompt_project", "prompt_table", "prompt_rule")}
    expected = matrix_export.to_csv(rows, columns, "inline", labels=labels)
    assert data == expected
    # Prompt pack: one copy box (st.code) and still one download button; filtered papers only by default
    at.multiselect(key=f"{scope}_export_columns").set_value([theory, method]).run()
    at.radio(key=f"{scope}_export_format_{language}").set_value("prompt").run()
    assert len(at.code) == 1 and "Nguyen2024b" in at.code[0].value
    at.button(key="ms_export_close").click().run()
    at.button_group(key=f"{scope}_health_{language}").set_value(["empty"]).run()
    at.button(key="ms_export").click().run()
    assert at.radio(key=f"{scope}_export_format_{language}").value == "prompt"
    label, *_ = _download(at, downloads)
    assert label == text["ms_download_n_one"].format(format=text["ms_fmt_prompt"], n=1)
    assert "Nguyen2024b" in at.code[0].value and "Giá trị nghiên cứu" not in at.code[0].value
    at.radio(key=f"{scope}_export_scope_{language}").set_value("all").run()
    label, *_ = _download(at, downloads)
    assert label == text["ms_download_n"].format(format=text["ms_fmt_prompt"], n=2)
    assert "Giá trị nghiên cứu" in at.code[0].value


@LANGUAGES
def test_small_fix_english_singular_case_variant(matrix_db, language, monkeypatch):
    from ui.v2 import page_matrix_studio as page

    text = STUDIO_TEXT[language]
    monkeypatch.setattr(page, "t", lambda key, **kwargs: text[key].format(**kwargs))
    assert page._count_text("ms_check_variants", 1) == text["ms_check_variants_one"].format(n=1)
    assert page._count_text("ms_check_variants", 2) == text["ms_check_variants"].format(n=2)
    assert page._count_text("ms_chip_variants", 1) == text["ms_chip_variants_one"].format(n=1)
    if language == EN:
        assert page._count_text("ms_check_variants", 1) == "1 case variant"
    else:   # Vietnamese and zh-TW keep the same words
        assert text["ms_check_variants_one"] == text["ms_check_variants"]
        assert text["ms_chip_variants_one"] == text["ms_chip_variants"]


# ---------- Batch 3 (two small fixes): every test runs in VI, EN and zh-TW ----------
def _walk(node):
    """Every element and block of the app in drawing order (dialogs included)."""
    yield node
    for child in getattr(node, "children", {}).values():
        yield from _walk(child)


def _position(at, element):
    return next(index for index, node in enumerate(_walk(at._tree)) if node is element)


@LANGUAGES
def test_batch3_english_singular_for_one_cell_change_and_paper(matrix_db, language, downloads):
    from ui.v2 import page_matrix_studio as page

    project, table, (theory, _) = matrix_db
    scope = f"ms_matrix_{table}"
    text = STUDIO_TEXT[language]
    at = _open(project, language)
    # one empty cell: the chip uses the singular text
    assert at.button_group(key=f"{scope}_health_{language}").options[0] == text["ms_chip_empty_one"].format(n=1)
    # one change: "1 cell will change", "Apply 1 change", toast "Changed 1 cell in Theory"
    at.button(key="ms_edit_tools").click().run()
    at.text_input(key=f"{scope}_find").set_value("Trust")
    at.text_input(key=f"{scope}_replacement").set_value("Belief")
    at.checkbox(key=f"{scope}_case").check()
    at.button(key=f"{scope}_preview").click().run()
    assert len(at.dataframe[1].value) == 1
    assert any(text["ms_will_change_one"].format(n=1) in item.value for item in at.markdown)
    assert at.button(key=f"{scope}_apply").proto.label == text["ms_apply_n_one"].format(n=1)
    at.button(key=f"{scope}_apply").click().run()
    assert [toast.value for toast in at.toast] == [text["ms_applied_one"].format(n=1, column="Theory")]
    # one filtered paper: scope option and download label
    at.button_group(key=f"{scope}_health_{language}").set_value(["empty"]).run()
    at.button(key="ms_export").click().run()
    assert at.radio(key=f"{scope}_export_scope_{language}").options == [
        text["ms_scope_all"].format(n=2), text["ms_scope_filtered_one"].format(n=1)]
    label, *_ = _download(at, downloads)
    assert label == text["ms_download_n_one"].format(format=text["ms_fmt_xlsx"], n=1)
    assert not at.exception
    # the texts the fixture cannot reach with a count of 1
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(page, "t", lambda key, **kwargs: text[key].format(**kwargs))
        assert page._count_text("ms_row_count", 1, n=0, total=1) == text["ms_row_count_one"].format(n=0, total=1)
        assert page._count_text("ms_row_count", 2, n=1, total=2) == text["ms_row_count"].format(n=1, total=2)
        assert page._count_text("ms_scope_all", 1) == text["ms_scope_all_one"].format(n=1)
        assert page._count_text("ms_export_warn_empty", 1) == text["ms_export_warn_empty_one"].format(n=1)
        for n, m, key in ((1, 2, "ms_export_warn_both_one"), (2, 1, "ms_export_warn_both_m_one"),
                          (1, 1, "ms_export_warn_both_one_m_one"), (2, 2, "ms_export_warn_both")):
            assert page._count_text("ms_export_warn_both", n, m=m) == text[key].format(n=n, m=m)
        if language == EN:
            assert page._count_text("ms_row_count", 1, n=1, total=1) == "1/1 paper"
            assert page._count_text("ms_export_warn_both", 1, m=1) == (
                "1 cell is empty and 1 cell is missing a page number. You can still export.")
            assert page._count_text("ms_apply_n", 2) == "Apply 2 changes"
    # VI and zh-TW have no plural: every new singular text is the same as its plural text
    for key, value in text.items():
        if key.endswith("_one") and language != EN:
            base = key.replace("_one_m_one", "").replace("_m_one", "").removesuffix("_one")
            assert value == text[base]
    if language == EN:
        shown = [item.value for item in (*at.markdown, *at.caption, *at.warning, *at.toast)]
        shown += [item.proto.label for item in (*at.button, *at.get("download_button"))]
        assert not [value for value in shown if any(word in value for word in ("1 cells", "1 changes", "1 papers"))]


@LANGUAGES
def test_batch3_long_preview_keeps_apply_above_a_scrolling_table(matrix_db, language, monkeypatch):
    import streamlit as st
    from core import db
    from ui.v2 import page_matrix_studio as page

    project, table, (theory, _) = matrix_db
    papers = [f"p{index:02d}" for index in range(20)]
    with db.get_connection() as conn:
        conn.executemany(
            """INSERT INTO shortlist (item_id, title, authors, first_author, year, citekey, project_id, starred)
               VALUES (?, ?, 'Tran, A.', 'Tran', 2023, ?, ?, 0)""",
            [(paper, f"Paper {paper}", f"Tran2023{paper}", project) for paper in papers],
        )
        conn.executemany(
            """INSERT INTO project_matrix_cells
               (table_id, column_id, paper_id, content, page_refs, updated_at)
               VALUES (?, ?, ?, 'trust', '[1]', 'original')""",
            [(table, theory, paper) for paper in papers],
        )
    heights = {}
    original = st.dataframe

    def record(data=None, *args, **kwargs):
        heights[kwargs.get("key")] = kwargs.get("height")
        return original(data, *args, **kwargs)

    monkeypatch.setattr(st, "dataframe", record)
    scope = f"ms_matrix_{table}"
    text = STUDIO_TEXT[language]
    at = _open(project, language)
    at.button(key="ms_edit_tools").click().run()
    at.text_input(key=f"{scope}_find").set_value("trust")
    at.text_input(key=f"{scope}_replacement").set_value("Belief")
    at.button(key=f"{scope}_preview").click().run()
    assert not at.exception
    diff = at.dataframe[1]
    assert len(diff.value) == 22
    # the preview table scrolls inside a fixed height instead of growing with the 22 rows
    assert heights[f"{scope}_diff"] == page.PREVIEW_HEIGHT < page.GRID_HEAD + page.GRID_ROW * 22
    # Preview, then Cancel and Apply, then the "will change" line and the table: Apply is never under the table
    apply = at.button(key=f"{scope}_apply")
    assert apply.proto.label == text["ms_apply_n"].format(n=22) and not apply.disabled
    will_change = next(item for item in at.markdown if text["ms_will_change"].format(n=22) in item.value)
    assert (_position(at, at.button(key=f"{scope}_preview")) < _position(at, at.button(key="ms_edit_cancel"))
            < _position(at, apply) < _position(at, will_change) < _position(at, diff))
    # a short preview keeps its own height
    at.text_input(key=f"{scope}_find").set_value("Trust")
    at.checkbox(key=f"{scope}_case").check()
    at.button(key=f"{scope}_preview").click().run()
    assert heights[f"{scope}_diff"] == page.GRID_HEAD + page.GRID_ROW
    at.button(key=f"{scope}_apply").click().run()
    assert not at.exception and not _has_key(at, "ms_edit_footer")


# ---------- Batch 4 (M-08): the grid names each table column with the Reader's C-number ----------
@LANGUAGES
def test_m08_custom_columns_use_the_reader_c_numbers(matrix_db, language):
    import json

    from ui.v2.i18n_b4 import B4_TEXT

    project, table, _ = matrix_db
    at = _open(project, language)
    columns, _, _ = matrix_tools.load_matrix(project, table)
    ordered = sorted(columns, key=lambda column: column.get("col_order") or 0)
    config = json.loads(at.dataframe[0].proto.columns)
    for number, column in enumerate(ordered, start=1):
        expected = B4_TEXT[language]["b4_col_label"].format(n=number, name=column["name"])
        assert config[column["name"]]["label"] == expected
    # Check and Citation key keep their own labels (no C-number)
    assert STUDIO_TEXT[language]["ms_check"] in config
