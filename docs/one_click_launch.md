# One-click launch and UI theme

Research EZ stays a **local** app (PDFs, SQLite database and `.env` never leave the computer).
These files only change how it is started and how it looks.

## 1. Start without typing commands

| File | What it does |
|---|---|
| `Research EZ v2.bat` | Double-click to start the **new interface** (`APP_v2.py`, which includes the classic 7 tabs as "Classic view"; `launcher.py --classic` starts `APP.py` alone). Uses `.venv`, starts Streamlit in the background on `localhost:8765`, waits until it is ready, then opens the app in its **own window** (Microsoft Edge or Chrome "app mode": no tabs, no address bar). If Research EZ is already running, it only opens the window again. |
| `Create Desktop Shortcut.bat` | Run once. Puts a **Research EZ** icon (from `assets/research_ez.ico`) on the Desktop (also a OneDrive Desktop). The shortcut starts the console minimized. |
| `launcher.py` | The logic behind both files (pure standard library). |

How to stop the app: close the small console window (taskbar), or press Ctrl+C in it.
Closing only the app window leaves the server running; double-clicking again re-opens the window.

Options (environment variables, all optional):

- `RESEARCH_EZ_PORT` – another port if 8765 is taken (if it is taken by something else, a free port is picked automatically).
- `RESEARCH_EZ_LANG` – `vi`, `en` or `zh` for the console messages (default: the Windows display language).
- `RESEARCH_EZ_WINDOW=browser` or `Research EZ v2.bat --browser` – open in a normal browser tab instead.

The old way still works: `streamlit run APP.py`.

### Why not a real installer (.exe)?

- **PyInstaller / packaging Streamlit**: possible but fragile (Streamlit, LangGraph, PyMuPDF need many hidden imports and data files), the result is hundreds of MB, and it must be rebuilt after every code change. Not worth it for a course project that changes daily.
- **pywebview (native window)**: needs `pythonnet` on Windows; I could not confirm support for Python 3.14 when this was written, so it was not chosen. Edge app mode gives almost the same look with no new dependency.

## 2. Theme and styling

| File | What it does |
|---|---|
| `.streamlit/config.toml` | Light **and** dark theme (blue primary color, softer sidebar, rounded corners), no usage statistics sent to Streamlit, developer menu hidden (`client.toolbarMode = "viewer"`). Active as soon as the file exists – no code change needed. |
| `ui/style.css` + `ui/style.py` | Extra CSS: pill-style language selector, rounded tabs with a clear active tab, button hover, card shadows, metric cards. Pure CSS, no text (nothing to translate). |

The main background colors stay `#ffffff` (light) and `#0e1117` (dark) because `APP.py` paints the sticky
language bar and tab bar with exactly these colors. The language bar keeps its height (68 px, `LANG_BAR_PX`).

### Local follow-up: wire the CSS into APP.py (one line)

Add this line directly after `st.set_page_config(page_title="Research EZ", layout="wide")` in `APP.py`:

```python
from ui.style import apply_style; apply_style()
```

Optional: `st.set_page_config(page_title="Research EZ", page_icon="assets/research_ez.ico", layout="wide")`
shows the same icon in the window title bar.

## 3. What was tested

- `tests/test_launcher.py` (17 tests): console texts in 3 languages, port choice, health check, a real Streamlit server
  started on localhost and checked, Edge/Chrome detection with fake Windows paths, app-window command and fallback,
  PowerShell shortcut script quoting, `.bat` files are CRLF + UTF-8, every `config.toml` key exists in Streamlit 1.67,
  `apply_style()` runs in Streamlit AppTest.
- The real `APP.py` was started on Linux with the theme + CSS and screenshotted (light and dark): all 7 tabs still fit
  in one row at 1400 px, language bar height unchanged.

**Not tested (needs Windows):** double-clicking the `.bat` files, the Edge app window, the Desktop shortcut,
the Windows display-language detection, and what happens when the console window is closed.
