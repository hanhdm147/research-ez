"""Repository guards: rules that used to be prose in AGENTS.md / CLAUDE.md.

Fast and offline. Run: python -m pytest tests/test_repo_guards.py -q
Exceptions name one exact line, import or string (debt of 2026-12-08): remove them, never add.
Every scan checks that it still sees known files, so it cannot pass on an empty list.
Not repeated here: ui/v2 i18n completeness (test_app_v2.py), feature wiring (test_feature_wiring.py).
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
from collections import Counter
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

TEXT_SUFFIXES = {".py", ".md", ".css", ".js", ".html", ".yaml", ".yml", ".json", ".toml",
                 ".txt", ".csv", ".bat", ".cmd", ".cff", ".svg"}
DEBT = json.loads((ROOT / "tests" / "repo_guard_debt.json").read_text(encoding="utf-8"))


def _git_files(*args: str) -> list[str]:
    """NUL separated, so git never quotes or escapes a path."""
    out = subprocess.run(["git", "ls-files", "-z", *args], cwd=ROOT, check=True, capture_output=True)
    return [n for n in out.stdout.decode("utf-8").split("\0") if n]


@lru_cache(maxsize=None)
def repo_files() -> tuple[str, ...]:
    """Tracked files plus new files that are not ignored (they are about to be committed)."""
    return tuple(n for n in _git_files("--cached", "--others", "--exclude-standard") if (ROOT / n).is_file())


@lru_cache(maxsize=None)
def tree(name: str) -> ast.Module:
    return ast.parse((ROOT / name).read_text(encoding="utf-8-sig"))


def anchored(names: list[str], *anchors: str) -> list[str]:
    """The scanned list must contain these files: a broken or empty scan fails here."""
    lost = sorted(set(anchors) - set(names))
    assert not lost, f"the guard no longer scans {lost} (update the anchors if a file was renamed)"
    return names


def text_files() -> list[str]:
    names = [n for n in repo_files() if Path(n).suffix.lower() in TEXT_SUFFIXES]
    return anchored(names, "AGENTS.md", "streamlit_app.py", "core/db.py", "docs/handoff_history.md",
                    "ui/v2/style_v2.css", "tests/test_repo_guards.py")


def py_files() -> list[str]:
    return anchored([n for n in repo_files() if n.endswith(".py")],
                    "ui/classic_tools.py", "core/db.py", "ui/v2/common.py", "tests/test_repo_guards.py")


def processing_files() -> list[str]:
    return anchored([n for n in py_files() if n.startswith(("core/", "services/"))],
                    "core/db.py", "core/scout_agent.py", "services/reader_team_graph.py")


def fingerprint(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


# ------------------------------------------------------------------ 1. secrets and data
# Case-insensitive: Windows treats Paper.PDF and Exports/ like paper.pdf and exports/.
FORBIDDEN = re.compile(
    r"(^|/)\.env(\.(?!example$)[^/]*)?$|\.(db|db-wal|db-shm|pdf)$|\.bak[0-9_a-z]*$|\.db\.bak"
    r"|^exports/|^data/(sjr|papers)/", re.IGNORECASE)


@pytest.mark.parametrize("name", [".env", "sub/.ENV", ".env.local", "a/Paper.PDF", "research.DB", "x.db-WAL",
                                  "research_gap.db.bak_before_x", "ui/classic_tools.py.BAK16", "Exports/shot.png",
                                  "data/SJR/rank.csv", "Data/Papers/a.txt"])
def test_forbidden_pattern_catches(name):
    assert FORBIDDEN.search(name)


@pytest.mark.parametrize("name", [".env.example", "core/db.py", "docs/exports.md", "data/journal_ranks.json"])
def test_forbidden_pattern_allows(name):
    assert not FORBIDDEN.search(name)


def test_no_secrets_or_local_data_in_git():
    tracked = anchored(_git_files(), "AGENTS.md", ".gitignore", ".env.example", "core/db.py")
    bad = [n for n in tracked if FORBIDDEN.search(n)]
    assert not bad, f"never commit these (see .gitignore): {bad}"


# ------------------------------------------------------------------ 2. line endings
def test_text_files_use_crlf():
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "* text=auto eol=crlf" in attrs
    bad = []
    for name in text_files():
        data = (ROOT / name).read_bytes()
        if data.count(b"\n") != data.count(b"\r\n"):
            bad.append(name)
    assert not bad, f"LF line endings (convert to CRLF): {bad}"


# ------------------------------------------------------------------ 3. UTF-8 and mojibake
# UTF-8 text that was decoded as latin-1 / cp1252, and the replacement character.
MOJIBAKE = re.compile("|".join([
    chr(0xFFFD),
    chr(0x00C3) + "[" + chr(0x0080) + "-" + chr(0x00BF) + "]",
    chr(0x00E2) + chr(0x20AC),
    chr(0x00C4) + chr(0x2018),
    chr(0x00E1) + chr(0x00BB),
    chr(0x00EF) + chr(0x00BB) + chr(0x00BF),
]))
# One exact line per entry (fingerprint of the stripped line): these describe or detect broken characters.
MOJIBAKE_ON_PURPOSE = {name: set(prints) for name, prints in DEBT["mojibake_lines"].items()}


def broken_lines(name: str, text: str) -> list[int]:
    allowed = MOJIBAKE_ON_PURPOSE.get(name, set())
    return [i for i, line in enumerate(text.split("\n"), 1)
            if MOJIBAKE.search(line) and fingerprint(line.strip()) not in allowed]


def test_mojibake_detector_catches():
    broken = "gi\u00e1 tr\u1ecb".encode("utf-8").decode("latin-1")
    assert broken_lines("core/db.py", broken) == [1]


def test_text_files_are_clean_utf8():
    bad = []
    for name in text_files():
        try:
            text = (ROOT / name).read_bytes().decode("utf-8-sig")
        except UnicodeDecodeError:
            bad.append(f"{name}: not UTF-8")
            continue
        bad += [f"{name}:{i}: broken characters" for i in broken_lines(name, text)]
    assert not bad, bad


# ------------------------------------------------------------------ 4. explicit encoding
def _lacks_encoding(call: ast.Call) -> bool:
    if any(k.arg == "encoding" for k in call.keywords):
        return False
    if isinstance(call.func, ast.Attribute):
        if call.func.attr == "read_text":
            return not call.args
        if call.func.attr == "write_text":
            return len(call.args) < 2
        return False
    if isinstance(call.func, ast.Name) and call.func.id == "open":
        mode = call.args[1] if len(call.args) > 1 else next(
            (k.value for k in call.keywords if k.arg == "mode"), None)
        return not (isinstance(mode, ast.Constant) and "b" in str(mode.value))
    return False


def test_encoding_detector_catches():
    calls = [n for n in ast.walk(ast.parse("open(p)\np.read_text()\np.write_text(s)\nopen(p, 'a')"))
             if isinstance(n, ast.Call)]
    assert len(calls) == 4 and all(_lacks_encoding(c) for c in calls)


def test_text_io_names_its_encoding():
    bad = [f"{name}:{n.lineno}" for name in py_files() for n in ast.walk(tree(name))
           if isinstance(n, ast.Call) and _lacks_encoding(n)]
    assert not bad, f'add encoding="utf-8" (Windows defaults to cp1252): {bad}'


# ------------------------------------------------------------------ 5. layering
UI_MODULES = {"streamlit", "ui", "classic_tools", "streamlit_app"}
UI_IMPORT_DEBT = {("core/journal_tiers.py", "streamlit.cache_resource")}


def test_processing_code_does_not_import_the_ui():
    bad = []
    for name in processing_files():
        for n in ast.walk(tree(name)):
            found = []
            if isinstance(n, ast.Import):
                found = [a.name for a in n.names if a.name.split(".")[0] in UI_MODULES]
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and (n.module or "").split(".")[0] in UI_MODULES:
                found = [f"{n.module}.{a.name}" for a in n.names]
            bad += [(name, m) for m in found if (name, m) not in UI_IMPORT_DEBT]
    assert not bad, f"core/ and services/ send event codes; the UI imports them, not the reverse: {bad}"


# ------------------------------------------------------------------ 6. no UI text in processing code
VI_OR_CJK = re.compile("[\u0103\u0111\u01a1\u01b0\u0102\u0110\u01a0\u01af\u1ea0-\u1ef9\u3400-\u9fff]")
STATUS_CALLS = {"emit", "_emit", "on_status"}


def test_no_new_translated_text_in_processing_code():
    """Vietnamese / Chinese literals: only the exact strings listed in repo_guard_debt.json (prompts,
    keyword lists, and the known messages of core/llm_speed_guard.py)."""
    bad = []
    for name in processing_files():
        left = Counter(DEBT["translated_strings"].get(name, []))
        for n in ast.walk(tree(name)):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and VI_OR_CJK.search(n.value):
                key = fingerprint(n.value)
                if left[key]:
                    left[key] -= 1
                else:
                    bad.append(f"{name}:{n.lineno}")
    assert not bad, f'use emit(on_status, "code", **params) and translate in the UI: {bad}'


def sentences_in_status_call(call: ast.Call) -> list[str]:
    if (getattr(call.func, "id", None) or getattr(call.func, "attr", None)) not in STATUS_CALLS:
        return []
    values = list(call.args) + [k.value for k in call.keywords]
    return [c.value for v in values for c in ast.walk(v)
            if isinstance(c, ast.Constant) and isinstance(c.value, str) and " " in c.value.strip()]


def test_status_detector_catches():
    call = ast.parse('emit(on_status, "Searching the library", n=1)').body[0].value
    assert sentences_in_status_call(call) == ["Searching the library"]


def test_status_calls_send_codes_not_sentences():
    """Any language, English included."""
    calls, bad = 0, []
    for name in processing_files():
        for n in ast.walk(tree(name)):
            if isinstance(n, ast.Call):
                calls += (getattr(n.func, "id", None) or getattr(n.func, "attr", None)) in STATUS_CALLS
                bad += [f"{name}:{n.lineno}: {text!r}" for text in sentences_in_status_call(n)]
    assert calls >= 30, f"only {calls} status calls found: was emit() renamed?"
    assert not bad, f"send an event code and numbers, translate in the UI: {bad}"


# ------------------------------------------------------------------ 7. ui/classic_tools.py i18n
def _app_languages() -> dict:
    """Run only the string tables of ui/classic_tools.py (LANGUAGES, *_TEXT and the merge loop)."""
    def is_table(node) -> bool:
        if isinstance(node, ast.ImportFrom):   # tables kept in ui/ modules
            return any(a.name.endswith("_TEXT") for a in node.names)
        if isinstance(node, ast.Assign):
            roots = [t for t in node.targets]
            while any(isinstance(t, ast.Subscript) for t in roots):
                roots = [t.value if isinstance(t, ast.Subscript) else t for t in roots]
            return any(isinstance(t, ast.Name) and (t.id == "LANGUAGES" or t.id.endswith("_TEXT")) for t in roots)
        if isinstance(node, (ast.For, ast.Expr)):
            return any(isinstance(n, ast.Name) and n.id == "LANGUAGES" for n in ast.walk(node)) and any(
                isinstance(n, ast.Attribute) and n.attr == "update" for n in ast.walk(node))
        return False

    module = ast.Module(body=[n for n in tree("ui/classic_tools.py").body if is_table(n)], type_ignores=[])
    space: dict = {}
    exec(compile(module, "ui/classic_tools.py", "exec"), space)   # our own source, string tables only
    return space["LANGUAGES"]


def test_app_py_languages_have_the_same_keys():
    tables = _app_languages()
    assert len(tables) == 3, list(tables)
    every = set().union(*tables.values())
    assert len(every) > 200, "the string tables of ui/classic_tools.py were not collected"
    missing = {lang: sorted(every - set(t)) for lang, t in tables.items() if every - set(t)}
    assert not missing, missing


# ------------------------------------------------------------------ 8. instruction files stay small
def test_agent_instructions_stay_small():
    def size(name):   # as stored by git (LF), the same on every machine
        return len((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))

    assert size("AGENTS.md") <= 4096, "AGENTS.md is loaded in every session: compress it"
    assert size("CLAUDE.md") <= 1024, "put shared rules in AGENTS.md, not in CLAUDE.md"
    assert "@AGENTS.md" in (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
