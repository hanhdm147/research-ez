"""FB-53 (spec v2): where Research EZ works well, shown to the user. Texts in ui/v2/i18n_ab.py.

fits_box()        Home: what the app is for (onboarding, HAX G1 / G2).
support_cell()    one short cell per paper for the Library table: ✓ / ⚠ / ✗ + label.
support_panel()   detail of one paper: badge, the reason, the cue, a one-click override (logged).
low_confidence()  Fix-flags screen: papers whose label is unsure, each with its cue and the override.
gap_note()        Evidence screen: a note only when (⚠ + ✗) / N >= 25 %.
"""

from __future__ import annotations

from typing import Dict, Optional

import streamlit as st

from ui.v2.common import t

ICON = {"good": "✓", "partial": "⚠", "none": "✗", "unknown": "?"}
BADGES = ("good", "partial", "none")


def _support() -> Dict[str, Dict]:
    try:
        from core.support import paper_support
        return paper_support()
    except Exception:  # noqa: BLE001 - an info box must never break a page
        return {}


def fits_box() -> None:
    with st.container(border=True, key="home_fits"):
        st.markdown(f"**🎯 {t('sup_fits_title')}**")
        st.markdown(f"- ✓ {t('sup_fits_good')}\n- ⚠ {t('sup_fits_partial')}\n- ✗ {t('sup_fits_none')}")


def support_cell(info: Optional[Dict]) -> str:
    if not info:
        return "—"
    return f"{ICON[info['badge']]} {t('sup_' + info['badge'])}" + (" ✎" if info.get("override") else "")


def _pick(ck: str, info: Dict, key: str) -> None:
    def changed():
        from core.support import set_override
        value = st.session_state.get(key)
        if value in BADGES:
            set_override(ck, value, note="ui")
    if st.session_state.get(key) not in BADGES:
        st.session_state[key] = info["badge"]
    st.segmented_control(t("sup_change"), BADGES, key=key, on_change=changed,
                         format_func=lambda b: f"{ICON[b]} {t('sup_' + b)}")


def support_panel(ck: str, info: Optional[Dict] = None) -> None:
    info = info or _support().get(ck)
    if not info:
        return
    st.markdown(f"**{ICON[info['badge']]} {t('sup_' + info['badge'])}** · {t('sup_why_' + info['badge'])}")
    st.caption(t("sup_cue_" + info["cue"]) + (" · " + t("sup_low") if info["confidence"] == "low" else "")
               + (" · " + t("sup_overridden", auto=t("sup_" + info["auto"])) if info.get("override") else ""))
    _pick(ck, info, f"sup_pick_{ck}")


def low_confidence() -> None:
    unsure = {ck: s for ck, s in _support().items() if s["confidence"] == "low" and not s.get("override")}
    if not unsure:
        return
    with st.expander(t("sup_unsure_title", n=len(unsure)), key="sup_unsure"):
        for ck, info in sorted(unsure.items()):
            st.markdown(f"**{ck}**")
            support_panel(ck, info)


def gap_note() -> None:
    try:
        from core.support import warning
        w = warning(_support())
    except Exception:  # noqa: BLE001
        return
    if w:
        st.warning(t("sup_gap_note", **w))
