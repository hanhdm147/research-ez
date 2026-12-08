"""Repository guards: rules that used to be prose in AGENTS.md / CLAUDE.md.

Fast and offline. Run: python -m pytest tests/test_repo_guards.py -q
Allowlists record debt that existed on 2026-12-08: shrink them, do not grow them.
Not repeated here: ui/v2 i18n completeness (test_app_v2.py), feature wiring (test_feature_wiring.py).
"""

from __future__ import annotations

import ast
import re
import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TEXT_SUFFIXES = {".py", ".md", ".css", ".js", ".html", ".yaml", ".yml", ".json", ".toml",
                 ".txt", ".csv", ".bat", ".cmd", ".cff", ".svg"}


def _git(*args: str) -> list[str]:
    out = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=ROOT, check=True,
                         capture_output=True, text=True, encoding="utf-8")
    return out.stdout.splitlines()


@lru_cache(maxsize=None)
def repo_files() -> tuple[str, ...]:
    """Tracked files plus new files that are not ignored (they are about to be committed)."""
    names = _git("ls-files", "--cached", "--others", "--exclude-standard")
    return tuple(n for n in names if (ROOT / n).is_file())


@lru_cache(maxsize=None)
def tree(name: str) -> ast.Module:
    return ast.parse((ROOT / name).read_text(encoding="utf-8-sig"))


def py_files(*prefixes: str) -> list[str]:
    return [n for n in repo_files() if n.endswith(".py") and (not prefixes or n.startswith(prefixes))]


def over_budget(found: dict[str, list], allowed: dict[str, int]) -> dict[str, list]:
    return {name: hits for name, hits in found.items() if len(hits) > allowed.get(name, 0)}


# ------------------------------------------------------------------ 1. secrets and data
FORBIDDEN = re.compile(r"(^|/)\.env$|\.(db|db-wal|db-shm|pdf|bak)$|\.db\.bak|^exports/|^data/(sjr|papers)/")


def test_no_secrets_or_local_data_in_git():
    bad = [n for n in _git("ls-files") if FORBIDDEN.search(n)]
    assert not bad, f"never commit these (see .gitignore): {bad}"


# ------------------------------------------------------------------ 2. line endings
def test_text_files_use_crlf():
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "* text=auto eol=crlf" in attrs
    bad = []
    for name in repo_files():
        if Path(name).suffix.lower() in TEXT_SUFFIXES:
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
MOJIBAKE_ON_PURPOSE = {   # these files describe or detect broken characters
    "Research_Gap_Copilot_Handoff.md", "core/db.py", "core/extract_openrouter.py", "eval/run_eval.py",
}


def test_text_files_are_clean_utf8():
    bad = []
    for name in repo_files():
        if Path(name).suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = (ROOT / name).read_bytes().decode("utf-8-sig")
        except UnicodeDecodeError:
            bad.append(f"{name}: not UTF-8")
            continue
        if name not in MOJIBAKE_ON_PURPOSE and MOJIBAKE.search(text):
            line = text[:MOJIBAKE.search(text).start()].count("\n") + 1
            bad.append(f"{name}:{line}: broken characters")
    assert not bad, bad


# ------------------------------------------------------------------ 4. explicit encoding
ENCODING_DEBT = {"ui/v2/pending_ui.py": 1}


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


def test_text_io_names_its_encoding():
    found = {}
    for name in py_files():
        hits = [n.lineno for n in ast.walk(tree(name)) if isinstance(n, ast.Call) and _lacks_encoding(n)]
        if hits:
            found[name] = hits
    bad = over_budget(found, ENCODING_DEBT)
    assert not bad, f'add encoding="utf-8" (Windows defaults to cp1252): {bad}'


# ------------------------------------------------------------------ 5. layering
UI_MODULES = {"streamlit", "ui", "APP", "APP_v2"}
UI_IMPORT_DEBT = {"core/journal_tiers.py": 1}   # st.cache_resource


def test_processing_code_does_not_import_the_ui():
    found = {}
    for name in py_files("core/", "services/"):
        hits = []
        for n in ast.walk(tree(name)):
            if isinstance(n, ast.Import):
                hits += [a.name for a in n.names if a.name.split(".")[0] in UI_MODULES]
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and (n.module or "").split(".")[0] in UI_MODULES:
                hits.append(n.module)
        if hits:
            found[name] = hits
    bad = over_budget(found, UI_IMPORT_DEBT)
    assert not bad, f"core/ and services/ send event codes; the UI imports them, not the reverse: {bad}"


# ------------------------------------------------------------------ 6. no UI text in processing code
VI_OR_CJK = re.compile("[ăđơưĂĐƠƯẠ-ỹ㐀-鿿]")
# String literals with Vietnamese / Chinese text: prompts, keyword lists and parsers are legitimate,
# user-facing messages are not (core/llm_speed_guard.py still has some: known debt).
TEXT_DEBT = {
    "core/citation_gate.py": 3, "core/db.py": 1, "core/effect_rules.py": 1, "core/flags.py": 1,
    "core/llm_speed_guard.py": 98, "core/paper_id.py": 3, "core/roles.py": 1, "core/scope.py": 1,
    "core/scout_agent.py": 2, "core/scout_field.py": 24, "core/scout_relevance.py": 1,
    "core/scout_store.py": 1, "core/zotero_models.py": 1, "services/reader_team_graph.py": 33,
}


def test_no_new_translated_text_in_processing_code():
    found = {}
    for name in py_files("core/", "services/"):
        hits = [n.lineno for n in ast.walk(tree(name))
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and VI_OR_CJK.search(n.value)]
        if hits:
            found[name] = hits
    bad = over_budget(found, TEXT_DEBT)
    assert not bad, f'use emit(on_status, "code", **params) and translate in the UI: {bad}'


# ------------------------------------------------------------------ 7. APP.py i18n
def _app_languages() -> dict:
    """Run only the string tables of APP.py (LANGUAGES, *_TEXT and the merge loop)."""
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

    module = ast.Module(body=[n for n in tree("APP.py").body if is_table(n)], type_ignores=[])
    space: dict = {}
    exec(compile(module, "APP.py", "exec"), space)   # our own source, string tables only
    return space["LANGUAGES"]


def test_app_py_languages_have_the_same_keys():
    tables = _app_languages()
    assert len(tables) == 3, list(tables)
    every = set().union(*tables.values())
    assert len(every) > 200, "the string tables of APP.py were not collected"
    missing = {lang: sorted(every - set(t)) for lang, t in tables.items() if every - set(t)}
    assert not missing, missing


# ------------------------------------------------------------------ 8. instruction files stay small
def test_agent_instructions_stay_small():
    def size(name):   # as stored by git (LF), the same on every machine
        return len((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))

    assert size("AGENTS.md") <= 4096, "AGENTS.md is loaded in every session: compress it"
    assert size("CLAUDE.md") <= 1024, "put shared rules in AGENTS.md, not in CLAUDE.md"
    assert "@AGENTS.md" in (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
