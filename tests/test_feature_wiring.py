"""Every core/*.py module is either used by the app or listed as FROZEN (with a reason) in
docs/feature_wiring.md. Rule from 2026-12-04: a feature is done only when the UI reaches it."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "feature_wiring.md"
ROOTS = ("streamlit_app.py", "ui/classic_tools.py")   # ui/classic_tools.py runs inside streamlit_app through ui/classic_embed.py (runpy)
SCOUT_ROOTS = ("ui/v2/page_scout.py", "ui/v2/page_reader.py", "ui/v2/page_litreview.py",
               "ui/v2/page_settings.py", "ui/v2/common.py", "ui/v2/page_matrix_studio.py")


def _imports(path: Path):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return set()
    out = set()
    for n in ast.walk(tree):   # also imports inside functions (the app imports lazily)
        if isinstance(n, ast.Import):
            out.update(a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            out.add(n.module)
            out.update(f"{n.module}.{a.name}" for a in n.names)
    return out


def _file(mod: str):
    p = ROOT / (mod.replace(".", "/") + ".py")
    if p.exists():
        return p
    p = ROOT / mod.replace(".", "/") / "__init__.py"
    return p if p.exists() else None


def reached(roots) -> set:
    seen, todo = set(), [ROOT / r for r in roots]
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        for m in _imports(f):
            g = _file(m)
            if g is not None and g not in seen:
                todo.append(g)
    return {p.stem for p in seen if p.parent.name == "core" and p.stem != "__init__"}


def core_modules() -> set:
    return {p.stem for p in (ROOT / "core").glob("*.py") if p.stem != "__init__"}


def frozen() -> dict:
    text = DOC.read_text(encoding="utf-8")
    part = text.split("## FROZEN", 1)[1].split("\n## ", 1)[0]
    rows = {}
    for line in part.splitlines():
        m = re.match(r"\|\s*([a-z0-9_]+)\s*\|\s*(.+?)\s*\|\s*$", line)
        if m and m.group(1) != "module":
            rows[m.group(1)] = m.group(2)
    return rows


def test_every_core_module_is_wired_or_frozen():
    missing = sorted(core_modules() - reached(ROOTS) - set(frozen()))
    assert not missing, ("core modules not reachable from the UI and not FROZEN in docs/feature_wiring.md: "
                         + ", ".join(missing))


def test_frozen_rows_are_real_and_explained():
    rows = frozen()
    assert rows, "FROZEN table not found"
    assert not set(rows) - core_modules(), "FROZEN lists modules that do not exist"
    assert not set(rows) & reached(ROOTS), "a FROZEN module is now wired: delete its row"
    assert all(len(r) >= 20 for r in rows.values()), "every FROZEN row needs a real reason"


def test_scout_screens_reach():
    scout = reached(SCOUT_ROOTS)
    for mod in ("scout_agent", "scout_search", "journal_tiers", "scout_store", "reader", "framing",
                "pdf_view", "verify", "llm", "matrix_tools", "matrix_export"):
        assert mod in scout, mod
