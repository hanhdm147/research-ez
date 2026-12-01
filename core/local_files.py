# core/local_files.py
"""Find and open the ORIGINAL copy of an uploaded PDF on this computer.

A browser upload only sends the file content and its name, never its folder.
So after upload we search a few folders (Downloads, Desktop... or folders the
user sets) for a file with the same name, size and content fingerprint.
This works because the app runs on the user's own computer.
"""

import hashlib
import os
import platform
import subprocess
from pathlib import Path
from typing import Iterable, List, Optional

MAX_FILES_SCANNED = 50_000  # safety limit per search


def default_source_dirs() -> List[str]:
    home = Path.home()
    return [str(home / d) for d in ("Downloads", "Desktop", "Documents") if (home / d).exists()]


def parse_dirs(value: str) -> List[str]:
    return [d.strip().strip('"') for d in value.split(";") if d.strip()]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def find_original(filename: str, size: int, sha256: str, folders: Iterable[str]) -> Optional[str]:
    """Return the full path of the same file in one of the folders, or None."""
    target = filename.lower()
    scanned = 0
    for folder in folders:
        if not os.path.isdir(folder):
            continue
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", ".venv", "AppData")]
            for name in files:
                scanned += 1
                if scanned > MAX_FILES_SCANNED:
                    return None
                if name.lower() != target:
                    continue
                path = Path(root) / name
                try:
                    if path.stat().st_size == size and _sha256_file(path) == sha256:
                        return str(path)
                except OSError:
                    continue
    return None


def original_exists(path: Optional[str]) -> bool:
    return bool(path) and os.path.isfile(path)


def open_file(path: str) -> None:
    """Open a file with the computer's default app (PDF reader)."""
    system = platform.system()
    if system == "Windows":
        os.startfile(path)  # noqa: S606 (local app, user's own file)
    elif system == "Darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


# ---------------------------------------------------------------- Zalo-style: real file paths
_PICKER_SCRIPT = r"""
import json, tkinter as tk
from tkinter import filedialog
root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
paths = filedialog.askopenfilenames(title="Choose PDF papers", filetypes=[("PDF files", "*.pdf")])
print(json.dumps(list(paths)))
"""


def pick_files_dialog() -> List[str]:
    """Open the computer's own 'Open file' window and return the FULL paths chosen.

    Like Zalo (a desktop app), this knows where each file really is, which a browser
    upload never tells us. It runs in a separate Python process so the window does not
    interfere with Streamlit. Works because the app runs on the user's own computer.
    """
    import json
    import sys

    done = subprocess.run([sys.executable, "-c", _PICKER_SCRIPT],
                          capture_output=True, text=True, timeout=600)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip()[-300:] or "file dialog failed")
    lines = [l for l in done.stdout.strip().splitlines() if l.strip()]
    return json.loads(lines[-1]) if lines else []


def reveal_in_folder(path: str) -> None:
    """Open the folder with the file highlighted (like Zalo 'Open folder').
    If that does not work, open the file itself."""
    system = platform.system()
    try:
        if system == "Windows":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        elif system == "Darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])
    except Exception:
        open_file(path)