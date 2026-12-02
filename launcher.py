"""One-click launcher for Research EZ (Windows first, also works on macOS/Linux).

What it does when you double-click "Research EZ v2.bat" (or the Desktop shortcut):
1. If Research EZ is already running on its port, it only opens the window again.
2. Otherwise it starts Streamlit in the background (no browser tab from Streamlit itself),
   waits until the server answers its health check, then opens the app in its own
   window: Microsoft Edge (or Chrome) "app mode" = a window without tabs or address bar,
   so it feels like desktop software. If neither is found, the default browser is used.
3. The console window stays open (minimized when started from the shortcut).
   Closing it, or pressing Ctrl+C in it, stops Research EZ.

Everything stays on this computer: the server listens on localhost only.

Usage:
    python launcher.py                 # start (or re-open) Research EZ (new interface, APP_v2.py)
    python launcher.py --classic       # start the classic 7-tab interface alone (APP.py)
    python launcher.py --browser       # open in a normal browser tab instead of an app window
    python launcher.py --no-window     # start the server only (used by tests)
    python launcher.py --shortcut      # create a "Research EZ" shortcut on the Desktop (Windows)

Settings (optional environment variables):
    RESEARCH_EZ_PORT    port number (default 8765, so it does not clash with other Streamlit apps on 8501)
    RESEARCH_EZ_LANG    language of the console messages: vi / en / zh (default: Windows display language)
    RESEARCH_EZ_WINDOW  "browser" = same as --browser
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Sequence

ROOT = Path(__file__).resolve().parent
APP_FILE = ROOT / "APP_v2.py"        # new interface; it includes APP.py as its "Classic view" page
CLASSIC_FILE = ROOT / "APP.py"
ICON_FILE = ROOT / "assets" / "research_ez.ico"
BAT_FILE = ROOT / "Research EZ v2.bat"
DEFAULT_PORT = 8765
HOST = "localhost"
START_TIMEOUT_S = 90  # first start after a reboot can be slow (imports, antivirus scan)

# Console messages in the three UI languages of the app (same codes as APP.py: vi / en / zh-TW).
LAUNCHER_TEXT = {
    "vi": {
        "starting": "🚀 Đang khởi động Research EZ... (lần đầu có thể mất 10–30 giây)",
        "ready": "✅ Research EZ đã sẵn sàng: {url}",
        "already": "ℹ️ Research EZ đang chạy rồi, mở lại cửa sổ: {url}",
        "keep_open": "Giữ cửa sổ này mở trong khi dùng app. Đóng cửa sổ này (hoặc bấm Ctrl+C) để tắt Research EZ.",
        "stopped": "👋 Đã tắt Research EZ.",
        "timeout": "❌ Research EZ không khởi động được sau {s} giây. Xem thông báo lỗi ở trên.",
        "crashed": "❌ Research EZ đã dừng bất ngờ (mã {code}). Xem thông báo lỗi ở trên.",
        "no_streamlit": "❌ Chưa cài Streamlit trong môi trường Python này. Chạy: pip install -r requirements.txt",
        "no_app": "❌ Không tìm thấy {file} trong {folder}.",
        "shortcut_ok": "✅ Đã tạo shortcut trên Desktop: {path}",
        "shortcut_fail": "❌ Không tạo được shortcut: {err}",
        "shortcut_windows_only": "Shortcut Desktop hiện chỉ hỗ trợ Windows.",
    },
    "en": {
        "starting": "🚀 Starting Research EZ... (the first start can take 10–30 seconds)",
        "ready": "✅ Research EZ is ready: {url}",
        "already": "ℹ️ Research EZ is already running, opening the window again: {url}",
        "keep_open": "Keep this window open while you use the app. Close it (or press Ctrl+C) to stop Research EZ.",
        "stopped": "👋 Research EZ has stopped.",
        "timeout": "❌ Research EZ did not start within {s} seconds. See the error messages above.",
        "crashed": "❌ Research EZ stopped unexpectedly (code {code}). See the error messages above.",
        "no_streamlit": "❌ Streamlit is not installed in this Python environment. Run: pip install -r requirements.txt",
        "no_app": "❌ {file} was not found in {folder}.",
        "shortcut_ok": "✅ Desktop shortcut created: {path}",
        "shortcut_fail": "❌ Could not create the shortcut: {err}",
        "shortcut_windows_only": "The Desktop shortcut is only supported on Windows for now.",
    },
    "zh": {
        "starting": "🚀 正在啟動 Research EZ……（第一次啟動可能需要 10–30 秒）",
        "ready": "✅ Research EZ 已就緒：{url}",
        "already": "ℹ️ Research EZ 已在執行中，重新開啟視窗：{url}",
        "keep_open": "使用應用程式時請保持此視窗開啟。關閉此視窗（或按 Ctrl+C）即可結束 Research EZ。",
        "stopped": "👋 Research EZ 已結束。",
        "timeout": "❌ Research EZ 在 {s} 秒內未能啟動。請查看上方的錯誤訊息。",
        "crashed": "❌ Research EZ 意外停止（代碼 {code}）。請查看上方的錯誤訊息。",
        "no_streamlit": "❌ 此 Python 環境尚未安裝 Streamlit。請執行：pip install -r requirements.txt",
        "no_app": "❌ 在 {folder} 中找不到 {file}。",
        "shortcut_ok": "✅ 已在桌面建立捷徑：{path}",
        "shortcut_fail": "❌ 無法建立捷徑：{err}",
        "shortcut_windows_only": "桌面捷徑目前僅支援 Windows。",
    },
}

# Windows display-language IDs (LANGID) that map to the app's languages.
_VI_LANGIDS = {0x042A}
_ZH_TW_LANGIDS = {0x0404, 0x0C04, 0x1404, 0x7C04}  # zh-TW, zh-HK, zh-MO, zh-Hant


# ----------------------------------------------------------------- language
def detect_lang(env: Optional[dict] = None, langid: Optional[int] = None) -> str:
    """Return "vi", "en" or "zh". RESEARCH_EZ_LANG wins; then the Windows display language."""
    env = os.environ if env is None else env
    forced = (env.get("RESEARCH_EZ_LANG") or "").strip().lower()
    if forced in LAUNCHER_TEXT:
        return forced
    if forced.startswith("zh"):
        return "zh"
    if langid is None and sys.platform == "win32":
        try:
            import ctypes
            langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        except Exception:
            langid = None
    if langid in _VI_LANGIDS:
        return "vi"
    if langid in _ZH_TW_LANGIDS:
        return "zh"
    if langid is None:  # macOS / Linux: look at LANG
        lang = (env.get("LANG") or "").lower()
        if lang.startswith("vi"):
            return "vi"
        if lang.startswith("zh_tw") or lang.startswith("zh_hk"):
            return "zh"
    return "en"


def say(lang: str, code: str, **params) -> None:
    message = LAUNCHER_TEXT[lang][code].format(**params)
    try:
        print(message, flush=True)
    except UnicodeEncodeError:  # very old consoles: drop what they cannot show
        enc = sys.stdout.encoding or "ascii"
        print(message.encode(enc, errors="replace").decode(enc), flush=True)


# ----------------------------------------------------------------- server
def app_url(port: int) -> str:
    return f"http://{HOST}:{port}"


def is_healthy(port: int, timeout: float = 1.0) -> bool:
    """True if a Streamlit server answers "ok" on /_stcore/health at this port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=timeout) as resp:
            return resp.status == 200 and resp.read(16).strip().lower() == b"ok"
    except (urllib.error.URLError, OSError, ValueError):
        return False


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def configured_port(env: Optional[dict] = None) -> int:
    env = os.environ if env is None else env
    try:
        port = int(env.get("RESEARCH_EZ_PORT", DEFAULT_PORT))
        return port if 1024 <= port <= 65535 else DEFAULT_PORT
    except ValueError:
        return DEFAULT_PORT


def streamlit_command(port: int, python: str = sys.executable, app: Optional[Path] = None) -> List[str]:
    """The command that starts the app server. Flags here override .streamlit/config.toml."""
    return [
        python, "-m", "streamlit", "run", str(app or APP_FILE),
        "--server.headless", "true",          # Streamlit must not open its own browser tab
        "--server.port", str(port),
        "--server.address", "localhost",      # reachable from this computer only
        "--browser.gatherUsageStats", "false",
    ]


def wait_until_ready(port: int, proc: Optional[subprocess.Popen], timeout: float = START_TIMEOUT_S,
                     check: Callable[[int], bool] = is_healthy, sleep: Callable[[float], None] = time.sleep) -> str:
    """Poll the health check. Returns "ready", "crashed" (process ended) or "timeout"."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            return "crashed"
        if check(port):
            return "ready"
        sleep(0.5)
    return "timeout"


# ----------------------------------------------------------------- window
def _windows_browser_candidates(env: dict) -> List[Path]:
    roots = [env.get("PROGRAMFILES(X86)"), env.get("PROGRAMFILES"), env.get("LOCALAPPDATA")]
    names = [Path("Microsoft/Edge/Application/msedge.exe"), Path("Google/Chrome/Application/chrome.exe")]
    # Edge first (installed on every Windows 10/11), then Chrome.
    return [Path(root) / name for name in names for root in roots if root]


def find_app_browser(env: Optional[dict] = None, platform: str = sys.platform,
                     exists: Callable[[Path], bool] = Path.is_file,
                     which: Callable[[str], Optional[str]] = shutil.which) -> Optional[str]:
    """Path of a Chromium browser that supports --app=URL (a window without tabs), or None."""
    env = os.environ if env is None else env
    if platform == "win32":
        for path in _windows_browser_candidates(env):
            if exists(path):
                return str(path)
        return which("msedge") or which("chrome")
    if platform == "darwin":
        for app in ("Microsoft Edge", "Google Chrome"):
            path = Path(f"/Applications/{app}.app/Contents/MacOS/{app}")
            if exists(path):
                return str(path)
        return None
    for name in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
        found = which(name)
        if found:
            return found
    return None


def app_window_command(browser: str, url: str) -> List[str]:
    return [browser, f"--app={url}", "--new-window", "--window-size=1400,900"]


def open_window(url: str, prefer_browser_tab: bool = False,
                popen: Callable[..., object] = subprocess.Popen,
                finder: Callable[[], Optional[str]] = find_app_browser,
                web_open: Callable[[str], bool] = webbrowser.open) -> str:
    """Open the app. Returns "app" (own window) or "browser" (normal default browser)."""
    if not prefer_browser_tab:
        browser = finder()
        if browser:
            try:
                popen(app_window_command(browser, url), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return "app"
            except OSError:
                pass
    web_open(url)
    return "browser"


# ----------------------------------------------------------------- shortcut
def shortcut_powershell(target: Path, workdir: Path, icon: Path) -> str:
    """PowerShell script that writes "Research EZ.lnk" on the (possibly OneDrive) Desktop."""
    def q(value: object) -> str:  # single-quoted PowerShell string
        return "'" + str(value).replace("'", "''") + "'"
    return "; ".join([
        "$desktop = [Environment]::GetFolderPath('Desktop')",
        "$path = Join-Path $desktop 'Research EZ.lnk'",
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($path)",
        f"$s.TargetPath = {q(target)}",
        f"$s.WorkingDirectory = {q(workdir)}",
        f"$s.IconLocation = {q(str(icon) + ',0')}",
        "$s.WindowStyle = 7",   # 7 = start minimized, so only the app window is in front
        "$s.Description = 'Research EZ'",
        "$s.Save()",
        "Write-Output $path",
    ])


def create_shortcut(lang: str) -> int:
    if sys.platform != "win32":
        say(lang, "shortcut_windows_only")
        return 1
    script = shortcut_powershell(BAT_FILE, ROOT, ICON_FILE)
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                             capture_output=True, text=True, check=True)
        say(lang, "shortcut_ok", path=out.stdout.strip())
        return 0
    except (OSError, subprocess.CalledProcessError) as err:
        detail = getattr(err, "stderr", "") or str(err)
        say(lang, "shortcut_fail", err=detail.strip())
        return 1


# ----------------------------------------------------------------- main
def run(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Start Research EZ and open it in its own window.")
    parser.add_argument("--browser", action="store_true", help="open in a normal browser tab")
    parser.add_argument("--no-window", action="store_true", help="start the server only")
    parser.add_argument("--shortcut", action="store_true", help="create a Desktop shortcut (Windows)")
    parser.add_argument("--port", type=int, default=None, help="port (default: RESEARCH_EZ_PORT or 8765)")
    parser.add_argument("--classic", action="store_true", help="start the classic interface (APP.py) alone")
    args = parser.parse_args(argv)

    lang = detect_lang()
    if args.shortcut:
        return create_shortcut(lang)
    app = CLASSIC_FILE if args.classic else APP_FILE
    if not app.is_file():
        say(lang, "no_app", file=app.name, folder=ROOT)
        return 1
    try:
        import streamlit  # noqa: F401  (only checks that it is installed in this .venv)
    except ImportError:
        say(lang, "no_streamlit")
        return 1

    prefer_tab = args.browser or os.environ.get("RESEARCH_EZ_WINDOW", "").lower() == "browser"
    port = args.port or configured_port()

    if is_healthy(port):  # started earlier: just bring the window back
        say(lang, "already", url=app_url(port))
        if not args.no_window:
            open_window(app_url(port), prefer_tab)
        return 0
    if port_in_use(port):  # something else uses this port: take any free one
        port = free_port()

    say(lang, "starting")
    proc = subprocess.Popen(streamlit_command(port, app=app), cwd=str(ROOT))
    try:
        state = wait_until_ready(port, proc)
        if state != "ready":
            if state == "timeout":
                say(lang, "timeout", s=START_TIMEOUT_S)
                proc.terminate()
            else:
                say(lang, "crashed", code=proc.returncode)
            return 1
        say(lang, "ready", url=app_url(port))
        if not args.no_window:
            open_window(app_url(port), prefer_tab)
        say(lang, "keep_open")
        return proc.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        say(lang, "stopped")


if __name__ == "__main__":
    sys.exit(run())
