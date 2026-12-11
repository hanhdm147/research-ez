from streamlit.testing.v1 import AppTest

from core import matrix_tools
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
    at.button_group(key=f"{scope}_health_{EN}").set_value("variants").run()
    assert len(at.dataframe[0].value) == 2
    at.checkbox(key=f"{scope}_starred").check().run()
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
    at.button_group(key=f"{scope}_health_{EN}").set_value("variants").run()
    at.button_group(key=f"{scope}_method_{EN}").set_value("harmonize").run()
    at.button_group(key="v2_lang_pick").set_value(VI).run()
    assert not at.exception
    assert at.session_state[f"{scope}_health"] == "variants"
    assert at.session_state[f"{scope}_method"] == "harmonize"
    at.multiselect(key=f"{scope}_harm_values_{theory}").set_value(["Trust"])
    at.text_input(key=f"{scope}_standard").set_value("Trust theory")
    at.button(key=f"{scope}_preview").click().run()
    at.button(key=f"{scope}_apply").click().run()
    assert not at.exception
    assert at.multiselect(key=f"{scope}_harm_values_{theory}").value == []
    assert at.text_input(key=f"{scope}_standard").value == ""
    at.checkbox(key=f"{scope}_starred").check().run()
    expected = STUDIO_TEXT[VI]["ms_edit_scope"].format(n=0, total=2)
    assert expected in [caption.value for caption in at.caption]


def test_grid_shows_only_the_chosen_columns_and_the_page_has_help(matrix_db):
    project, table, (theory, _) = matrix_db
    at = AppTest.from_file("../APP_v2.py", default_timeout=30)
    at.session_state["v2_lang"] = ZH
    at.run()
    at.button(key="stepper_matrix_studio").click().run()
    at.selectbox(key="ms_project").select(project).run()
    at.multiselect(key=f"ms_matrix_{table}_export_columns").set_value([theory]).run()
    assert not at.exception
    assert list(at.dataframe[0].value.columns) == [STUDIO_TEXT[ZH]["ms_citekey"], STUDIO_TEXT[ZH]["ms_title"],
                                                   "Theory"]
    first_line = STUDIO_TEXT[ZH]["help_page_matrix_studio"].splitlines()[0]
    assert any(first_line in item.value for item in at.markdown)
