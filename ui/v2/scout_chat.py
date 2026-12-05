"""Screen 1 chat with the agent team (FB-96): event codes of core/scout_agent.py -> chat bubbles.

Logic (who says what, in which order) is here and tested; the look (HTML of bubbles, team strip, graph strip)
is in the render_* functions and the ".rez-chat" block of style_v2.css. Nothing here invents a message: each
bubble is one event of the real LangGraph run, translated by the chat_<code> keys of ui/v2/i18n_scout.py
(fallback: the ev_<code> log line).

Avatars: Microsoft Fluent Emoji 3D (MIT licence, static/agents/LICENSE-fluentui-emoji.txt), 96 px PNGs
embedded as data URIs (cached); the plain emoji is the fallback when a file is missing.
"""

from __future__ import annotations

import base64
import functools
from html import escape
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import streamlit as st

from core.scout_agent import AGENT_OF
from ui.v2.common import lang, t

AGENT_DIR = Path(__file__).resolve().parents[2] / "static" / "agents"

# id -> name, emoji, avatar file, bubble accent (pastel, text stays dark: contrast >= 4.5:1)
PERSONAS: Dict[str, Dict[str, str]] = {
    "alvin": {"name": "Alvin", "emoji": "🐨", "file": "koala_3d.png", "accent": "#E8EEF6"},
    "mimi": {"name": "MiMi", "emoji": "🐱", "file": "cat_face_3d.png", "accent": "#FDF0E1"},
    "leo": {"name": "Leo", "emoji": "🐧", "file": "penguin_3d.png", "accent": "#E6F2FA"},
    "bella": {"name": "Bella", "emoji": "🐝", "file": "honeybee_3d.png", "accent": "#FFF6D6"},
    "user": {"name": "", "emoji": "🐸", "file": "frog_3d.png", "accent": "#7C5CE0"},
}
TEAM = ("alvin", "mimi", "leo", "bella")

# the graph strip: one pill per worker node, in the order of a normal run
STRIP = (("intake", "alvin"), ("trend_finder", "mimi"), ("search_openalex", "leo"), ("score_and_draft", "bella"),
         ("human_review", "user"))

# the agent layer each node shows (Han's article "5 layers of an AI agent", 05/12): context, loop, router,
# harness; evals are the tests (tests/test_scout_chat.py checks the order of the trace)
# keys sc_layer_<node> in ui/v2/i18n_scout.py

# a big emoji "sticker" after some bubbles (Hân's reference image, 05/12)
STICKERS = {"sc_trend_level_rising": "📈", "sc_hand_off_broaden": "🤔", "sc_rank_done": "🎉", "sc_saved": "✅",
            "sc_ask_user": "👀"}


def name_of(who: str) -> str:
    return PERSONAS[who]["name"] or t("sc_you")


def role_of(who: str) -> str:
    return t("sc_role_" + who)


@functools.lru_cache(maxsize=16)
def avatar_uri(who: str) -> str:
    """data: URI of the agent's avatar PNG ("" when the file is missing: the emoji is shown instead)."""
    p = AGENT_DIR / PERSONAS.get(who, PERSONAS["alvin"])["file"]
    if not p.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")


def _has(key: str) -> bool:
    from ui.v2.i18n import EN, V2_TEXT
    return key in (V2_TEXT.get(lang()) or {}) or key in V2_TEXT[EN]


def _key(code: str, params: Dict) -> Optional[str]:
    if code == "sc_hand_off":
        key = f"chat_sc_hand_off_{params.get('to', '')}"
        return key if _has(key) else ("ev_sc_hand_off" if _has("ev_sc_hand_off") else None)
    for key in ("chat_" + code, "ev_" + code):
        if _has(key):
            return key
    return None


def chat_messages(events: Iterable[Dict], idea: str = "") -> List[Dict]:
    """Bubbles of a run: [{who, text, sticker, code}], the user's idea first.
    events: the graph's state["log"] ({node, code, params}) or a job log, where a {"code": "node",
    "params": {"node": ...}} marker comes before the events of that node. Codes not meant for the chat
    (LLM provider switches, unknown codes) are dropped, never shown raw."""
    out: List[Dict] = []
    if idea and idea.strip():
        out.append({"who": "user", "text": idea.strip(), "sticker": "", "code": "idea"})
    node = None
    for ev in events or []:
        code = ev.get("code") or ""
        params = dict(ev.get("params") or {})
        if code == "node":
            node = params.get("node")
            continue
        if not code.startswith("sc_") or code == "sc_idea_received":
            continue
        key = _key(code, params)
        if code.startswith("sc_hand_off") and params.get("to"):
            params["to"] = name_of(str(params["to"]).split("_")[0])
        if key is None:
            continue
        who = "user" if code == "sc_review_done" else AGENT_OF.get(ev.get("node") or node or "", "alvin")
        try:
            text = t(key, **params)
        except Exception:  # noqa: BLE001
            continue
        out.append({"who": who, "text": text, "sticker": STICKERS.get(code, ""), "code": code})
    return out


def typing_note(events: List[Dict]) -> str:
    """While an agent works: the last LLM attempt of its step ("Sending to OpenRouter · model…"), so a long
    wait for a free model is visible (walk 05/12: Bella waited 40 s with no sign of life). "" otherwise."""
    for ev in reversed(list(events or [])):
        code = ev.get("code") or ""
        if code in ("llm_try", "llm_switch"):
            p = dict(ev.get("params") or {})
            p["model"] = str(p.get("model") or "").split(",")[0][:48]
            try:
                return t("ev_" + code, **p)
            except Exception:  # noqa: BLE001
                return ""
        if code == "node" or code.startswith("sc_"):
            return ""
    return ""


def nodes_done(events: Iterable[Dict]) -> List[str]:
    """Worker nodes that finished, in order (from job-log markers or the node field of state-log events)."""
    seen: List[str] = []
    for ev in events or []:
        n = (ev.get("params") or {}).get("node") if ev.get("code") == "node" else ev.get("node")
        if n and n not in seen:
            seen.append(n)
    return seen


# ------------------------------------------------------------------ look (HTML + .rez-chat CSS)
def _avatar(who: str, size: int = 34) -> str:
    uri = avatar_uri(who)
    if uri:
        return f'<img class="rez-ava" src="{uri}" width="{size}" height="{size}" alt="{escape(name_of(who))}">'
    return f'<span class="rez-ava rez-ava-emoji">{PERSONAS[who]["emoji"]}</span>'


def chat_html(messages: List[Dict], typing: Optional[str] = None, note: str = "") -> str:
    """The chat body: bubbles (user right, agents left), stickers, an optional "… is typing" bubble."""
    parts = ['<div class="rez-chat">']
    prev = None
    for m in messages:
        who = m["who"]
        side = "me" if who == "user" else "bot"
        first = who != prev
        head = ""
        if first and side == "bot":
            head = f'<div class="rez-chat-name">{escape(name_of(who))} · {escape(role_of(who))}</div>'
        ava = _avatar(who) if first else '<span class="rez-ava rez-ava-gap"></span>'
        parts.append(f'<div class="rez-row rez-{side}" style="--acc:{PERSONAS[who]["accent"]}">{ava}'
                     f'<div class="rez-col">{head}<div class="rez-bubble">{escape(m["text"])}</div></div></div>')
        if m.get("sticker"):
            parts.append(f'<div class="rez-sticker">{m["sticker"]}</div>')
        prev = who
    if typing and typing in PERSONAS and typing != "user":
        parts.append(f'<div class="rez-row rez-bot" style="--acc:{PERSONAS[typing]["accent"]}">{_avatar(typing)}'
                     f'<div class="rez-col"><div class="rez-chat-name">{escape(t("sc_chat_typing", name=name_of(typing)))}'
                     f'</div><div class="rez-bubble rez-typing"><i></i><i></i><i></i>'
                     + (f'<span class="rez-typing-note">{escape(note)}</span>' if note else "")
                     + '</div></div></div>')
    parts.append("</div>")
    return "".join(parts)


def graph_strip_html(done: List[str], current: Optional[str]) -> str:
    """LangGraph nodes as pills: done ✓, running highlighted (the real order of the stream)."""
    pills = []
    for node, who in STRIP:
        cls = "on" if node == current else ("done" if node in done else "todo")
        mark = "✓ " if cls == "done" else ""
        pills.append(f'<span class="rez-node rez-node-{cls}">{_avatar(who, 20)}{mark}{escape(name_of(who))}'
                     f'<small>{escape(role_of(who))}</small>'
                     f'<em class="rez-layer">{escape(t("sc_layer_" + node))}</em></span>')
    return '<div class="rez-strip">' + '<span class="rez-arrow">→</span>'.join(pills) + "</div>"


def team_html() -> str:
    cards = []
    for who in TEAM:
        cards.append(f'<div class="rez-agent">{_avatar(who, 44)}<div><b>{escape(name_of(who))}</b>'
                     f'<span>{escape(role_of(who))}</span><small>{escape(t("sc_does_" + who))}</small></div></div>')
    return '<div class="rez-team">' + "".join(cards) + "</div>"


def render_team() -> None:
    st.html(team_html())


def render_chat(messages: List[Dict], typing: Optional[str], done: List[str], current: Optional[str],
                note: str = "") -> None:
    st.html(graph_strip_html(done, current))
    with st.container(height=430, key="sc_chat_scroll", autoscroll=True):
        st.html(chat_html(messages, typing, note))
