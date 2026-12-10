"""Guard motion declarations in the v2 and Reader stylesheets."""

import re
from pathlib import Path

import pytest

from ui.v2.theme_tokens import STRUCTURE

ROOT = Path(__file__).resolve().parents[1]
V2 = "ui/v2/style_v2.css"
READER = "components/pdf_annotator/frontend/reader.css"
TIME = r"(-?(?:\d+\.?\d*|\.\d+))(ms|s)"
TIME_TOKEN = re.compile(rf"(?<![\w.-]){TIME}(?![\w-])")
PDF_SURFACE = re.compile(r"\bcanvas\b|\.rezc-pdf-(?:sheet|marks?)\b|\[data-pdf-page\b|\.textLayer\b")
FOCUS_DRAWER = 'body:has(#reader-focus-top) :is(.st-key-rd_head, [data-testid="stSidebar"])'
LEGACY_TIMING = {
    (V2, FOCUS_DRAWER, "transition", "visibility 0s var(--reader-hide-delay), transform 140ms var(--reader-hide-delay)"),
    (V2, FOCUS_DRAWER, "transition-duration", "0s"),
}
TRANSITION_ITEMS = re.compile(r",(?![^()]*\))")
MOTION_EASE = "cubic-bezier(0.22, 1, 0.36, 1)"


def rules(css, reduced=False):
    """Read brace-delimited CSS rules, including rules nested in media queries."""
    consumed = 0
    for match in re.finditer(r"([^{}]+)\{", css):
        if match.start() < consumed:
            continue
        selector = match[1].strip()
        depth = 1
        for brace in re.finditer(r"[{}]", css[match.end():]):
            depth += 1 if brace[0] == "{" else -1
            if not depth:
                break
        end = match.end() + brace.start()
        body = css[match.end():end]
        consumed = end + 1
        if selector.startswith("@"):
            yield from rules(body, reduced or "prefers-reduced-motion: reduce" in selector)
        else:
            yield selector, body, reduced


@pytest.mark.parametrize("path", [V2, READER])
def test_motion_css(path):
    css = re.sub(r"/\*.*?\*/", "", (ROOT / path).read_text(encoding="utf-8"), flags=re.S)
    variables = dict(re.findall(r"(--[\w-]+):\s*([^;]+);", css))
    variables.update({name: value[0] for name, value in STRUCTURE.items()})
    checked = 0
    for selector, body, reduced in rules(css):
        declarations = re.findall(r"(?:^|;)\s*((?:transition|animation)[\w-]*)\s*:\s*([^;]+)", body)
        for prop, raw in declarations:
            value = raw.removesuffix("!important").strip()
            context = (path, selector, prop, value)
            assert not PDF_SURFACE.search(selector), context
            if prop not in {"transition", "transition-duration", "transition-property"}:
                continue
            assert not re.search(r"\ball\b", value), context
            if context in LEGACY_TIMING or value == "none":
                continue
            resolved = re.sub(r"var\((--[\w-]+)\)", lambda match: variables[match[1]], value)
            allowed = {"transform", "opacity"}
            if path == V2 and "button[data-rez-hide]" in selector:
                allowed.update({"background-color", "border-color"})
            for item in TRANSITION_ITEMS.split(resolved):
                item = item.strip()
                if prop in {"transition", "transition-property"}:
                    assert item.split()[0] in allowed, context
                if prop == "transition-property":
                    continue
                times = TIME_TOKEN.findall(item)
                assert times, context
                amount, unit = times[0]
                duration = float(amount) * (1000 if unit == "s" else 1)
                assert 150 <= duration <= 300 or (reduced and duration == 0.01), context
                if prop == "transition":
                    assert MOTION_EASE in item, context
                checked += 1
    assert checked
