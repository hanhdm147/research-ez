"""Tests for launcher.py (one-click start) and the UI look files (.streamlit/config.toml, ui/style.*).

The Windows parts (Edge app window, Desktop shortcut, .bat files) cannot run on Linux CI;
here they are tested with fake paths / fake Popen, and the .bat files are checked as text.
"""

import subprocess
import sys
import textwrap
import tomllib
from pathlib import Path

import pytest

import launcher

ROOT = Path(__file__).resolve().parents[1]


# ----------------------------------------------------------------- texts
def test_launcher_texts_exist_in_all_three_languages():
    langs = set(launcher.LAUNCHER_TEXT)
    assert langs == {"vi", "en", "zh"}
    keys = set(launcher.LAUNCHER_TEXT["en"])
    for lang in langs:
        assert set(launcher.LAUNCHER_TEXT[lang]) == keys, lang
        for code, message in launcher.LAUNCHER_TEXT[lang].items():
            assert message.strip(), (lang, code)


def test_detect_lang():
    assert launcher.detect_lang({"RESEARCH_EZ_LANG": "vi"}, langid=0x0409) == "vi"
    assert launcher.detect_lang({"RESEARCH_EZ_LANG": "zh-TW"}, langid=0x0409) == "zh"
    assert launcher.detect_lang({}, langid=0x042A) == "vi"   # Windows display language Vietnamese
    assert launcher.detect_lang({}, langid=0x0404) == "zh"   # Traditional Chinese (Taiwan)
    assert launcher.detect_lang({}, langid=0x0409) == "en"
    assert launcher.detect_lang({"LANG": "vi_VN.UTF-8"}, langid=None) in {"vi", "en"}


# ----------------------------------------------------------------- server helpers
def test_configured_port():
    assert launcher.configured_port({}) == launcher.DEFAULT_PORT
    assert launcher.configured_port({"RESEARCH_EZ_PORT": "9000"}) == 9000
    assert launcher.configured_port({"RESEARCH_EZ_PORT": "abc"}) == launcher.DEFAULT_PORT
    assert launcher.configured_port({"RESEARCH_EZ_PORT": "80"}) == launcher.DEFAULT_PORT


def test_streamlit_command_is_local_and_headless():
    cmd = launcher.streamlit_command(8765, python="py")
    assert cmd[:4] == ["py", "-m", "streamlit", "run"]
    assert cmd[4].endswith("APP_v2.py")   # the new interface (it includes APP.py as a page)
    assert launcher.streamlit_command(8765, python="py", app=launcher.CLASSIC_FILE)[4].endswith("APP.py")
    flags = dict(zip(cmd[5::2], cmd[6::2]))
    assert flags["--server.headless"] == "true"
    assert flags["--server.port"] == "8765"
    assert flags["--server.address"] == "localhost"


def test_wait_until_ready_states():
    class Proc:
        def __init__(self, code):
            self.code = code

        def poll(self):
            return self.code

    no_sleep = lambda s: None
    assert launcher.wait_until_ready(1, Proc(None), timeout=5, check=lambda p: True, sleep=no_sleep) == "ready"
    assert launcher.wait_until_ready(1, Proc(1), timeout=5, check=lambda p: False, sleep=no_sleep) == "crashed"
    assert launcher.wait_until_ready(1, None, timeout=0.05, check=lambda p: False, sleep=no_sleep) == "timeout"


def test_health_check_on_closed_port_is_false():
    assert launcher.is_healthy(launcher.free_port(), timeout=0.2) is False


# ----------------------------------------------------------------- window
def test_find_app_browser_prefers_edge_on_windows():
    env = {"PROGRAMFILES(X86)": r"C:\PF86", "PROGRAMFILES": r"C:\PF", "LOCALAPPDATA": r"C:\Users\u\AppData\Local"}
    present = {Path(r"C:\PF86") / "Microsoft/Edge/Application/msedge.exe",
               Path(r"C:\PF") / "Google/Chrome/Application/chrome.exe"}
    found = launcher.find_app_browser(env, "win32", exists=lambda p: p in present, which=lambda n: None)
    assert found.endswith("msedge.exe")
    only_chrome = {Path(r"C:\PF") / "Google/Chrome/Application/chrome.exe"}
    found = launcher.find_app_browser(env, "win32", exists=lambda p: p in only_chrome, which=lambda n: None)
    assert found.endswith("chrome.exe")
    assert launcher.find_app_browser(env, "win32", exists=lambda p: False, which=lambda n: None) is None


def test_open_window_uses_app_mode_then_falls_back():
    calls = []
    mode = launcher.open_window("http://localhost:1", popen=lambda cmd, **k: calls.append(cmd),
                                finder=lambda: "msedge.exe", web_open=lambda u: calls.append(("web", u)))
    assert mode == "app"
    assert calls[0][:2] == ["msedge.exe", "--app=http://localhost:1"]

    calls.clear()
    mode = launcher.open_window("http://localhost:1", popen=lambda cmd, **k: calls.append(cmd),
                                finder=lambda: None, web_open=lambda u: calls.append(("web", u)))
    assert mode == "browser" and calls == [("web", "http://localhost:1")]

    calls.clear()
    mode = launcher.open_window("http://localhost:1", prefer_browser_tab=True, popen=lambda cmd, **k: calls.append(cmd),
                                finder=lambda: "msedge.exe", web_open=lambda u: calls.append(("web", u)))
    assert mode == "browser" and calls == [("web", "http://localhost:1")]


def test_shortcut_script_quotes_paths():
    script = launcher.shortcut_powershell(Path(r"C:\Users\O'Brien\app\Research EZ.bat"), Path(r"C:\app"),
                                          Path(r"C:\app\assets\research_ez.ico"))
    assert "GetFolderPath('Desktop')" in script          # works with a OneDrive Desktop too
    assert "O''Brien" in script                            # single quote escaped for PowerShell
    assert "$s.WindowStyle = 7" in script


def test_shortcut_refuses_outside_windows(monkeypatch, capsys):
    monkeypatch.setattr(launcher.sys, "platform", "linux")
    assert launcher.create_shortcut("en") == 1
    assert "Windows" in capsys.readouterr().out


# ----------------------------------------------------------------- real server start (localhost only)
def test_streamlit_server_starts_and_answers_health(tmp_path, monkeypatch):
    app = tmp_path / "tiny_app.py"
    app.write_text("import streamlit as st\nst.write('hello')\n", encoding="utf-8")
    monkeypatch.setattr(launcher, "APP_FILE", app)
    port = launcher.free_port()
    proc = subprocess.Popen(launcher.streamlit_command(port), cwd=str(tmp_path),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert launcher.wait_until_ready(port, proc, timeout=60) == "ready"
        assert launcher.is_healthy(port)
        assert launcher.port_in_use(port)
    finally:
        proc.terminate()
        proc.wait(timeout=15)


# ----------------------------------------------------------------- Windows files as text
@pytest.mark.parametrize("name", ["Research EZ v2.bat", "Create Desktop Shortcut.bat"])
def test_bat_files_use_crlf_and_the_venv(name):
    raw = (ROOT / name).read_bytes()
    assert b"\r\n" in raw and raw.count(b"\n") == raw.count(b"\r\n"), "cmd.exe needs CRLF"
    text = raw.decode("utf-8")
    assert "chcp 65001" in text   # switch the console to UTF-8 before any non-ASCII echo
    assert text.index("chcp 65001") < text.index("Không")
    assert r".venv\Scripts\python.exe" in text and "launcher.py" in text
    assert 'cd /d "%~dp0"' in text


def test_icon_file_exists():
    data = (ROOT / "assets" / "research_ez.ico").read_bytes()
    assert data[:4] == b"\x00\x00\x01\x00"   # ICO header


# ----------------------------------------------------------------- theme and CSS
def _flatten(table, prefix=""):
    for key, value in table.items():
        if isinstance(value, dict):
            yield from _flatten(value, f"{prefix}{key}.")
        else:
            yield f"{prefix}{key}"


def test_config_toml_has_only_known_streamlit_options():
    from streamlit import config
    data = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    keys = list(_flatten(data))
    assert keys
    unknown = [k for k in keys if k not in config._config_options_template]
    assert unknown == []
    # APP.py paints the sticky bars with page_background() of ui/v2/theme_tokens.py (FB-89):
    # it must be the page colour of config.toml in both themes
    from ui.v2.theme_tokens import page_background
    assert data["theme"]["light"]["backgroundColor"] == page_background("light")
    assert data["theme"]["dark"]["backgroundColor"] == page_background("dark")


def test_style_helpers():
    from ui import style
    css = style.load_css()
    assert "[data-testid=" in css and "<" not in css   # pure CSS, no HTML and no UI text
    assert style.style_block("") == ""
    assert style.style_block("a{}").startswith("<style>")
    assert style.load_css(str(ROOT / "ui" / "missing.css")) == ""


def test_apply_style_runs_in_a_streamlit_app():
    from streamlit.testing.v1 import AppTest
    script = textwrap.dedent(f"""
        import sys
        sys.path.insert(0, {str(ROOT)!r})
        import streamlit as st
        st.set_page_config(page_title="t", layout="wide")
        from ui.style import apply_style; apply_style()
        st.title("ok")
    """)
    at = AppTest.from_string(script).run(timeout=30)
    assert not at.exception
    assert at.title[0].value == "ok"
