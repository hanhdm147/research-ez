"""Screen 3 redesign, batch R1: manual reading only, back to the project, two-row top bar."""

import json

import pytest
from test_reader_matrix_store import matrix_env  # noqa: F401
from test_ui_spark_3c import _reader

from core import library_storage as library
from core import reader_matrix_store as mstore
from ui.v2.i18n import EN, LANG_NAMES, V2_TEXT


def _payload(at):
    [component] = at.get("bidi_component")
    return json.loads(component.proto.json)


@pytest.mark.parametrize("language", LANG_NAMES)
def test_new_labels_in_every_language(matrix_env, language):
    at, iid = _reader(v2_lang=language)
    pid = at.selectbox(key="rm_project_select").value
    text = V2_TEXT[language]
    back = at.button(key=f"rm_back_project_{pid}")
    assert back.label == text["rm_back_project"] and back.proto.icon == ":material/arrow_back:"
    assert at.button(key=f"rm_assign_{iid}").label == text["b4_assign"]   # batch 4 R-04: "Assign"
    assert at.button(key=f"rm_act_snowball_{iid}").label == text["ls_nav_snowball"] == text["ls_snowball_tab"]
    assert at.button(key=f"rm_act_overview_{iid}").label == text["rm_act_overview"]
    assert at.button(key=f"rm_act_pdf_{iid}").label == text["rm_act_manage_pdf"]


def test_no_assistant_team_on_screen_three(matrix_env):
    at, _ = _reader()
    assert not [w for w in at.segmented_control if w.key == "rm_read_mode"]
    assert not [b for b in at.button if (b.key or "").startswith(("rm_team", "reader_team", "rd_add_"))]
    assert "translate" not in _payload(at)["labels"]


@pytest.mark.parametrize("view", ["read", "matrix"])
def test_back_button_opens_the_picked_project_on_documents(matrix_env, view):
    at, _ = _reader()
    other = library.create_project("Second project")["id"]
    paper = library.save_library_paper("Paper of the second project")["item_id"]
    library.assign_papers_to_project([paper], other)
    at.session_state["rm_top_tab"] = view
    at.run()
    at.selectbox(key="rm_project_select").set_value(other).run()
    at.button(key=f"rm_back_project_{other}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["ls_scope"] == other
    assert at.session_state["ls_tabs"] == V2_TEXT[EN]["ls_documents"]


@pytest.mark.parametrize(("action", "tab"), [("overview", "ls_documents"), ("snowball", "ls_snowball_tab"),
                                             ("pdf", "ls_documents")])
def test_more_menu_project_actions(matrix_env, action, tab):
    at, iid = _reader()
    pid = at.selectbox(key="rm_project_select").value
    at.button(key=f"rm_act_{action}_{iid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["ls_scope"] == pid
    assert at.session_state["ls_tabs"] == V2_TEXT[EN][tab]
    if action == "pdf":
        assert at.session_state["ls_detail_id"] == iid
    if action == "snowball":
        assert at.session_state[f"ls_sb_seeds_{pid}"] == [iid]


def test_active_column_progress_and_assign_request(matrix_env):
    at, iid = _reader()
    pid = at.selectbox(key="rm_project_select").value
    [table] = mstore.list_matrix_tables(pid)
    tid = table["id"]
    mstore.update_matrix_table(tid, "Table 1", [
        {"id": mstore.get_matrix_table(tid)["columns"][0]["id"], "name": "Theory"}, {"name": "Sample"}])
    first, second = [c["id"] for c in mstore.get_matrix_table(tid)["columns"]]
    mstore.upsert_matrix_cell(tid, first, iid, "N/A")                 # N/A counts as done
    at.run()
    assert at.get_by_key(f"rd_columns_{iid}").proto.popover.label == "1/2 columns"   # batch 4 R-04
    assert _payload(at)["active_column_id"] == first and _payload(at)["assign_request"] is None
    at.selectbox(key=f"rm_active_col_{tid}").set_value(second).run()
    at.button(key=f"rm_assign_{iid}").click().run()
    assert not at.exception
    data = _payload(at)
    assert data["active_column_id"] == second and data["assign_request"]["nonce"]
    at.run()
    assert _payload(at)["assign_request"] is None                    # sent once
