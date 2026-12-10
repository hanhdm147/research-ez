Motion Spec - Research EZ Scout ("Spark" v2)
Status: Draft (2026-12-10). Runtime: local Streamlit 1.67, 1366x768, light & dark, VI / EN / zh-TW. Inspiration: motion principles adapted from google-gemini/demolab (skills/gemini-frontend-design/SKILL.md, Apache License 2.0 - concepts only, no code copied).

Goal
Restrained, GPU-composited micro-motion so controls feel responsive without distracting from reading or replaying on reruns. Rules: (1) 150-300 ms, cubic-bezier(0.22,1,0.36,1), no ease-in, no transition: all. (2) Only transform and opacity. (3) Motion triggered only by :hover/:active or client-side JS, never by mount. (4) PDF canvas, sheets, text layer, marks are static. (5) Visible at rest (opacity 1); instant under prefers-reduced-motion in main doc and Reader iframe.

Scope per screen
Global shell & sidebar: Effect 1 (sidebar lime rail + 2px label nudge, 200 ms); Effect 2 (button/stepper/lang/help/scroll lift -1px and press scale 0.985, 160 ms); KPI lift -2px instead of box-shadow (220 ms); inactive tabs opacity 0.78 -> 1.
Screen 1 Scout: hub cards lift (Effect 3); shortlist row title nudge (Effect 4); .sc-preview-bubble entrance (Effect 5); native scroll kept; LangGraph run indicators unchanged.
Screen 2 Library: Effect 2 buttons; paper title nudge; native scroll kept.
Screen 3 Reader: evidence/page chips lift and press (Effect 4); Effect 6 inside reader.css for outline rows, thumbnails, mini buttons, selection popup. Zero motion on canvas/page/text layer/marks.
Screen 4 Lit Review & Gaps: gap cards/leads/candidates lift (Effect 3, weak-gap cards stay still); PDF jump chips (Effect 4).
Settings: inherits Effect 2 only.
CSS tokens
theme_tokens.py STRUCTURE: keep existing --rez-dur-* and --rez-ease-spring; add --rez-motion-fast 160ms, --rez-motion-base 200ms, --rez-motion-slow 260ms, --rez-motion-ease cubic-bezier(0.22, 1, 0.36, 1). reader.css (iframe does not inherit): --rezc-motion-fast 160ms, --rezc-motion-base 180ms, --rezc-motion-ease on .rezc-pdf-annotator.

Acceptance criteria
Every new rule: 150-300 ms, the ease above, only transform/opacity.
Any rerun (filter, keep/discard, language switch, tab switch, AI read) causes no replayed entrance on cards, sidebar, headers, tables.
PDF canvas/sheet/page/textLayer/marks: no transition, no animation; zoom/scroll/jump stay instant.
prefers-reduced-motion: all transitions <= 0.01 ms in app and iframe; rez-pulse/rez-blink do not loop.
Light/dark x VI/EN/zh-TW at 1366x768: no horizontal overflow, no clipped diacritics/CJK, AA contrast kept.
No ">" added in style_v2.css; tests/test_ui_theme.py passes.
Out of scope
PDF canvas motion; mount/rerun entrance animations; scroll-driven effects and parallax; layout-property transitions (width, height, padding, margin, top, left, box-shadow, expander height, sidebar width); idle decorative loops; rewriting rez-pulse/rez-blink/rezc-pdf-flash (only tighten reduced-motion).
