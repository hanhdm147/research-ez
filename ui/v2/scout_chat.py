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
import json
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

# Section 12: no detached emoji stickers; each bubble shows Tier 1 plain speech + Tier 2 LangGraph trace tag
STICKERS: Dict[str, str] = {}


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
    if code == "sc_field_start" and not params.get("journals"):
        return "chat_sc_field_start_estimated"
    if code == "sc_hand_off":
        if params.get("search"):
            return "chat_sc_hand_off_search"
        key = f"chat_sc_hand_off_{params.get('to', '')}"
        return key if _has(key) else ("ev_sc_hand_off" if _has("ev_sc_hand_off") else None)
    if code == "sc_dynamic_concepts" and not params.get("concepts"):
        return "chat_sc_dynamic_empty"
    if code == "sc_search_done":
        if params.get("broad") and _has("chat_sc_search_done_broad"):
            return "chat_sc_search_done_broad"
        if params.get("again") and _has("chat_sc_search_done_low"):
            return "chat_sc_search_done_low"
        if params.get("enough") is False and _has("chat_sc_search_done_stop"):
            return "chat_sc_search_done_stop"
    for key in ("chat_" + code, "ev_" + code):
        if _has(key):
            return key
    return None


def _trace_key(code: str, raw_to: str = "") -> str:
    if code == "idea":
        return "trace_idea"
    if code == "sc_hand_off":
        return f"trace_sc_hand_off_{raw_to}"
    if code.startswith("sc_trend_papers"):
        return "trace_sc_trend_papers"
    if code.startswith("sc_trend_level_"):
        return "trace_sc_trend_level"
    if code.startswith("sc_trend_news"):
        return "trace_sc_trend_news"
    if code.startswith("sc_trend_web"):
        return "trace_sc_trend_web"
    if code.startswith("sc_drafts_"):
        return "trace_sc_drafts"
    return "trace_" + code


def trace_for(code: str, params: Optional[Dict] = None, raw_to: str = "") -> str:
    """Tier 2 LangGraph trace badge text (always shown under every chat bubble by default)."""
    p = dict(params or {})
    if code == "sc_hand_off_broaden":
        p.setdefault("min_found", 5)
    tk = "trace_sc_hand_off_search" if code == "sc_hand_off" and p.get("search") else _trace_key(code, raw_to)
    if _has(tk):
        return t(tk, **p)
    return f"LangGraph · {code}"


def chat_messages(events: Iterable[Dict], idea: str = "") -> List[Dict]:
    """Bubbles of a run: [{who, text, sticker, code}], the user's idea first.
    events: the graph's state["log"] ({node, code, params}) or a job log, where a {"code": "node",
    "params": {"node": ...}} marker comes before the events of that node. Codes not meant for the chat
    (LLM provider switches, unknown codes) are dropped, never shown raw."""
    out: List[Dict] = []
    if idea and idea.strip():
        out.append({"who": "user", "text": idea.strip(), "sticker": "", "code": "idea",
                    "trace": trace_for("idea")})
    node = None
    for ev in events or []:
        code = ev.get("code") or ""
        params = dict(ev.get("params") or {})
        if code == "node":
            node = params.get("node")
            continue
        if not code.startswith("sc_") or code == "sc_idea_received":
            continue
        if code == "sc_abstracts_filled" and int(params.get("found") or 0) <= 0:
            continue                     # Section 12: omit "filled 0 missing abstracts"
        if code == "sc_hand_off_broaden":
            params.setdefault("min_found", 5)
        if code == "sc_search_done":
            params.setdefault("min_found", 5)
        if code == "sc_field_start":
            params["mode"] = t("sc_field_" + params["mode"])
            params["fields"] = params.get("fields") or t("sc_f_all")
        raw_to = str(params.get("to") or "")
        key = _key(code, params)
        if code.startswith("sc_hand_off") and params.get("to"):
            params["to"] = name_of(str(params["to"]).split("_")[0])
        if key is None:
            continue
        who = ("mimi" if params.get("search_agent") == "mimi" else
               "user" if code in ("sc_review_done", "sc_keywords_chosen", "sc_field_start")
               else AGENT_OF.get(ev.get("node") or node or "", "alvin"))
        try:
            text = t(key, **params)
        except Exception:  # noqa: BLE001
            continue
        links = [lk for lk in (params.get("links") or []) if isinstance(lk, dict)
                 and str(lk.get("url") or "").startswith(("https://", "http://"))]
        if code == "sc_trend_web" and not links and params.get("titles"):   # runs before FB-105: titles only
            text = f"{text} {params['titles']}"
        out.append({"who": who, "text": text, "sticker": "", "code": code, "links": links,
                    "trace": trace_for(code, params, raw_to)})
    return out


def typing_note(events: List[Dict]) -> str:
    """While an agent works: the last LLM attempt of its step ("Sending to OpenRouter · model…"), so a long
    wait for a free model is visible (walk 05/12: Bella waited 40 s with no sign of life). "" otherwise."""
    for ev in reversed(list(events or [])):
        code = ev.get("code") or ""
        if code == "speed_stage":
            return t("sc_speed_" + ev["params"]["stage"])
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


def chat_html(messages: List[Dict], typing: Optional[str] = None, note: str = "",
              *, typing_key: str = "sc_chat_typing") -> str:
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
        # FB-105: web sources as links that open in a new tab (read them while the agents work)
        links = "".join(f'<li><a href="{escape(lk["url"], quote=True)}" target="_blank" rel="noopener noreferrer">'
                        f'{escape(str(lk.get("title") or lk["url"]))}</a></li>' for lk in m.get("links") or [])
        links = f'<ul class="rez-links">{links}</ul>' if links else ""
        trace_txt = m.get("trace") or trace_for(m.get("code") or "")
        trace_html = f'<div class="rez-trace">{escape(trace_txt)}</div>' if trace_txt else ""
        parts.append(f'<div class="rez-row rez-{side}" style="--acc:{PERSONAS[who]["accent"]}">{ava}'
                     f'<div class="rez-col">{head}<div class="rez-bubble">{escape(m["text"])}{links}</div>'
                     f'{trace_html}</div></div>')
        prev = who
    if typing and typing in PERSONAS and typing != "user":
        parts.append(f'<div class="rez-row rez-bot" style="--acc:{PERSONAS[typing]["accent"]}">{_avatar(typing)}'
                     f'<div class="rez-col"><div class="rez-chat-name">{escape(t(typing_key, name=name_of(typing)))}'
                     '</div><div class="rez-bubble rez-typing" style="align-self:flex-start">'
                     '<i></i><i></i><i></i></div>'
                     + (f'<small class="rez-typing-note">{escape(note)}</small>' if note else "")
                     + '</div></div>')
    parts.append("</div>")
    return "".join(parts)


def _strip_target(current: Optional[str], hitl: Optional[str] = None) -> Optional[str]:
    """Map current worker / HITL interrupt to one of the 5 strip pills."""
    if hitl == "keywords" or current in ("intake", "confirm_keywords"):
        return "intake"
    if hitl == "review" or current == "human_review":
        return "human_review"
    if current == "snowball":
        return "search_openalex"
    return current


def graph_strip_html(done: List[str], current: Optional[str], hitl: Optional[str] = None) -> str:
    """Section 12: 5 compact pills on a single row (no '→'), highlighting HITL #1 on Alvin and HITL #2 on You."""
    active = _strip_target(current, hitl)
    pills = []
    for node, who in STRIP:
        is_hitl = (node == "intake" and hitl == "keywords") or (node == "human_review" and hitl == "review")
        if node == active:
            cls = "on rez-node-hitl" if is_hitl else "on"
        elif node == "intake" and "intake" in done and ("confirm_keywords" in done or hitl != "keywords"):
            cls = "done"
        elif node in done:
            cls = "done"
        else:
            cls = "todo"
        mark = "✓ " if cls == "done" else ""
        pills.append(f'<span class="rez-node rez-node-{cls}">{_avatar(who, 18)}'
                     f'<span class="rez-node-txt"><b>{mark}{escape(name_of(who))}</b>'
                     f'<small>{escape(role_of(who))}</small>'
                     f'<em class="rez-layer">{escape(t("sc_layer_" + node))}</em></span></span>')
    return '<div class="rez-strip">' + "".join(pills) + "</div>"


def team_html() -> str:
    cards = []
    for who in TEAM:
        cards.append(f'<div class="rez-agent">{_avatar(who, 44)}<div><b>{escape(name_of(who))}</b>'
                     f'<span>{escape(role_of(who))}</span><small>{escape(t("sc_does_" + who))}</small></div></div>')
    return '<div class="rez-team">' + "".join(cards) + "</div>"


def render_team() -> None:
    st.html(team_html())


# ------------------------------------------------------------------ FB-112 soap bubbles (Hân 05/12)
BUBBLE_EMOJI = ("❤", "🤣", "🎉", "😍", "👏", "✨", "🫧", "🙌")
BUBBLE_MAX = 6          # at most this many at a time
BUBBLE_SIZE = (28, 56)  # px
BUBBLE_RISE = (9, 15)   # seconds from bottom to top
BUBBLE_OPACITY = (0.25, 0.35)
BUBBLE_RIGHT_PROB = 2 / 3        # UX-3 (Item 4): 2x as many bubbles on the right half (away from agent text)
BUBBLE_LEFT_X = (5, 48)
BUBBLE_RIGHT_X = (52, 95)


def bubbles_html(hide_label: str = "") -> str:
    """Soap bubbles that float up behind the chat bubbles; a mouse sweep pops one and shows "+1 <emoji>"
    (no score). Behind the text (z-index), small, slow and faint; off under prefers-reduced-motion. The
    layer lives in the chat dialog, outside the 0.8 s chat fragment, so the animation does not restart."""
    emoji = ",".join(f'"{e}"' for e in BUBBLE_EMOJI)
    return f"""<style>
.st-key-sc_chat_scroll {{ position: relative; }}
/* sticky at the top of the scroll box with the box's own height (set by the script) and a negative bottom
   margin: it covers what is visible however far the chat is scrolled, and takes no space */
.rez-bub-layer {{ position: sticky; top: 0; flex: none; width: 100%; overflow: hidden; pointer-events: none;
  z-index: 0; border-radius: 18px; }}
.st-key-sc_chat_scroll .rez-chat {{ position: relative; z-index: 1; }}
/* the chat's wrapper blocks would catch the mouse first: only the text bubbles (select, links) and the soap
   bubbles take it; the scroll box itself still scrolls */
.st-key-sc_chat_scroll [data-testid="stLayoutWrapper"],
.st-key-sc_chat_scroll [data-testid="stElementContainer"],
.st-key-sc_chat_scroll .rez-chat, .st-key-sc_chat_scroll .rez-chat * {{ pointer-events: none; }}
.st-key-sc_chat_scroll button, .st-key-sc_chat_scroll input,
.st-key-sc_chat_scroll textarea, .st-key-sc_chat_scroll label,
.st-key-sc_chat_scroll [role="button"] {{ pointer-events: auto; }}
.st-key-sc_chat_scroll .rez-bubble, .st-key-sc_chat_scroll .rez-bubble * {{ pointer-events: auto; }}
.st-key-sc_chat_scroll .rez-bub {{ position: absolute; bottom: -64px; border-radius: 50%; pointer-events: auto;
  cursor: pointer;
  background: radial-gradient(circle at 32% 30%, rgba(255,255,255,.95) 0 8%, rgba(186,230,253,.55) 40%,
    rgba(167,139,250,.45) 75%, rgba(255,255,255,.6) 100%);
  border: 1px solid rgba(255,255,255,.85); box-shadow: inset -3px -4px 8px rgba(124,92,224,.25);
  animation-name: rez-rise; animation-timing-function: linear; animation-fill-mode: forwards; }}
@keyframes rez-rise {{ to {{ transform: translate(var(--dx), var(--rise)); }} }}
.rez-plus {{ position: absolute; font-weight: 700; font-size: 15px; color: #5B3FC4; pointer-events: none;
  animation: rez-plus .9s ease-out forwards; }}
@keyframes rez-plus {{ from {{ opacity: 1; transform: translateY(0); }} to {{ opacity: 0; transform: translateY(-34px); }} }}
@media (prefers-reduced-motion: reduce) {{ .rez-bub-layer {{ display: none; }} }}
</style>
<script>
(function () {{
  var script = document.currentScript;
  var dialog = script && script.closest('[role="dialog"]');
  var hideLabel = {json.dumps(hide_label)};
  if (dialog && hideLabel) {{
    var close = dialog.querySelector('button[aria-label="Close"]');
    if (close) {{
      close.setAttribute("aria-label", hideLabel);
      close.dataset.rezHide = hideLabel;
    }}
  }}
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (window.__rezBubbles) return;
  window.__rezBubbles = true;
  var EMOJI = [{emoji}];
  function rnd(a, b) {{ return a + Math.random() * (b - a); }}
  function layer() {{
    var box = document.querySelector(".st-key-sc_chat_scroll");
    if (!box) return null;
    var l = box.querySelector(":scope > .rez-bub-layer");
    if (!l) {{ l = document.createElement("div"); l.className = "rez-bub-layer"; box.prepend(l); }}
    var h = box.clientHeight;
    l.style.height = h + "px"; l.style.marginBottom = (-h) + "px";
    return l;
  }}
  function pop(b, l) {{
    var p = document.createElement("span");
    p.className = "rez-plus";
    p.textContent = "+1 " + EMOJI[Math.floor(Math.random() * EMOJI.length)];
    var br = b.getBoundingClientRect(), lr = l.getBoundingClientRect();
    p.style.left = (br.left - lr.left) + "px"; p.style.top = (br.top - lr.top) + "px";
    l.appendChild(p); b.remove();
    setTimeout(function () {{ p.remove(); }}, 950);
  }}
  setInterval(function () {{
    var l = layer();            // no chat on screen: this tick does nothing (the interval is cheap)
    if (!l || l.querySelectorAll(".rez-bub").length >= {BUBBLE_MAX}) return;
    var b = document.createElement("span"), s = rnd({BUBBLE_SIZE[0]}, {BUBBLE_SIZE[1]});
    b.className = "rez-bub";
    b.style.width = s + "px"; b.style.height = s + "px";
    var x = Math.random() < {BUBBLE_RIGHT_PROB:.4f} ? rnd({BUBBLE_RIGHT_X[0]}, {BUBBLE_RIGHT_X[1]}) : rnd({BUBBLE_LEFT_X[0]}, {BUBBLE_LEFT_X[1]});
    b.style.left = x.toFixed(1) + "%";
    b.style.marginLeft = (-s / 2).toFixed(0) + "px";
    b.style.opacity = rnd({BUBBLE_OPACITY[0]}, {BUBBLE_OPACITY[1]}).toFixed(2);
    b.style.setProperty("--dx", rnd(-30, 30).toFixed(0) + "px");
    b.style.setProperty("--rise", (-(l.clientHeight + 70)) + "px");
    b.style.animationDuration = rnd({BUBBLE_RISE[0]}, {BUBBLE_RISE[1]}).toFixed(1) + "s";
    b.addEventListener("pointerenter", function () {{ pop(b, l); }}, {{ once: true }});
    b.addEventListener("animationend", function () {{ b.remove(); }});
    l.appendChild(b);
  }}, 1500);
}})();
</script>"""


def render_bubbles(hide_label: str) -> None:
    st.html(bubbles_html(hide_label), unsafe_allow_javascript=True)
