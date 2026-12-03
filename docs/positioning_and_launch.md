# Positioning and open-source launch (external advice, 2026-12-03)

Source: an external AI's advice on how to position Research EZ and launch it as open source, pasted by
Hân on 2026-12-03. Part A is our check against the repository; Part B is the advice, verbatim. The work
it implies is logged as the **Launch** group (FB-23 to FB-29) in `docs/feedback_backlog.md`, to be done
**after** batches A and B and the evaluation (FB-16).

**Chosen tagline (A):** "Turn empirical PDFs into page-cited evidence, honest small-corpus gaps, and a
draft SEM/hypothesis model."

## Part A. Check against the repository (2026-12-03)

| Advice | State of the repository |
|---|---|
| Scrub git history for `.env` / keys / PDFs | Checked with `git log --all`: no `.env`, `*.db` or `*.pdf` file was ever committed (only `.env.example`), and no OpenRouter (`sk-or-`) or Google API key pattern (`AIza…`) appears in any diff. Re-check right before going public. |
| Copyright: never commit PDFs | PDFs are ignored (`data/papers/`). But `eval/gold/` and `eval/output/` hold short verbatim quotes (≤ 40 words each) and answer keys of copyrighted papers; review them before a public release (keep, shorten or move to a private repo). |
| LICENSE, `CITATION.cff` | Neither exists yet. |
| Windows launcher | Exists (`Research EZ v2.bat`, `Create Desktop Shortcut.bat`, `launcher.py`); no Mac launcher. |
| Demo DB without an API key | Not built; the app can already browse an existing DB without keys (only extraction and AI jobs need them). |
| Disclose that PDF text goes to OpenRouter / Gemini | True of the current design (one full-text call per paper); not stated in a README yet. |
| ASReview LAB, bibliometrix as models; JOSS (no APC) vs. SoftwareX (APC) | Not checked by us; the advice itself marks the 2026 JOSS scope and the SoftwareX fee as unverified. |
| Vietnamese / Taiwanese PhD groups as the first channel | Fits the three-language UI that Hân decided to keep. |

## Part B. The advice, verbatim

1. Positioning & Taglines
The niche is right, not too narrow: quantitative management, IS, marketing, tourism, and education PhDs share the same SEM/regression/experiment workflow and literature-to-model bottleneck. Your copy is wordy—tighten it:

* A: "Turn empirical PDFs into page-cited evidence, honest small-corpus gaps, and a draft SEM/hypothesis model." (Strongest—concrete deliverables in PhD language.)
* B: "Local-first AI workbench for hypothesis-driven literature reviews in management & social science."
* C: "From PDF folder to TCCM matrix, cited gaps, and hypotheses for SEM & experimental researchers."

2. First User, Job, & 10-Minute Aha

* Persona: 1st–3rd year management/IS/marketing/tourism PhD student facing a proposal defense or journal R&R, using SmartPLS/SPSS/R with minimal Python.
* Job: Defend "why these hypotheses?" without manually coding 30 PDFs in Excel.
* 10-min Aha: Open the bundled demo DB (no API key required) $\to$ click one construct pair $\to$ see every direct/mediated/moderated test with yellow-boxed PDF quotes, a TCCM table, and a live hypothesis diagram.

3. One Defensible Reason to Exist
Elicit, SciSpace, Consensus, Gemini Notebook, and ResearchRabbit stop at paper-level tables or chat. Your only moat is relationship-level ($X \to Y$, mediator, moderator) synthesis with construct harmonization and TCCM-to-model export—local, free (BYO key), and page-auditable. Be honest: if extraction accuracy and construct clarity don't visibly beat dropping 20 PDFs into Gemini Notebook, you have no moat.
4. What Earns Stars & Adoption
Social-science researchers star tools that are no-code, citable, and thesis-ready. Proven models include ASReview LAB (Apache-2.0, Zenodo DOI, ReadTheDocs, Nature Machine Intelligence paper) and bibliometrix / biblioshiny (no-code Shiny UI, `CITATION.cff`, prominent citation block, peer-reviewed papers). Concrete checklist:

* README: 30-second GIF (PDF $\to$ boxed quote $\to$ model export) above the fold + 3-line install.
* One-click setup: `pip`/`uv` install + double-click Windows `.bat` and Mac `.command` launchers; bundle a pre-extracted demo DB so users explore before entering keys.
* Academic trust: Apache-2.0/MIT license, `CITATION.cff`, Zenodo DOI, thesis-ready Word/Excel templates (TCCM + Hypothesis tables), docs site, and later a JOSS paper (zero APC; verify updated 2026 scope rules) over SoftwareX (paid APC; exact 2026 Elsevier fee unverified).

5. Distribution Channels (Ranked for a Solo Dev)

1. Vietnamese & Taiwanese/Chinese PhD Facebook/LINE/Zalo groups—your unfair advantage; VI/EN/zh-TW UI converts fast.
2. SmartPLS & quant-methods groups (Facebook/LinkedIn/forums)—exact SEM audience.
3. Reddit (`r/PhD`, `r/AskAcademia`)—candid "built for my thesis + RAG benchmark" GIF post.
4. LinkedIn & ResearchGate—strong reach in business, tourism, and HRM.
5. Conferences (PACIS/AMCIS/ICIS)—demo/TREO talk after evaluation.
6. Bluesky / X—weak solo ROI without an existing audience.

6. Must Be True Before Going Public

* Quality: Stable 4-screen flow, zero silent row drops, published Research EZ vs. RAG benchmark in README.
* Privacy: Scrub git history for `.env`/keys; keep keys local; disclose clearly that PDF text goes to OpenRouter/Gemini APIs.
* User cost: Document free-tier rate limits and crash-safe resume upfront.
* Copyright: Never commit copyrighted PDFs. Build the demo from CC-BY open-access papers or ship extracted tables/JSON only.

7. 30-Day Solo Launch Plan

* Week 1: Freeze features, scrub secrets/PDFs, add Apache-2.0/MIT license, `CITATION.cff`, Windows/Mac launchers, and a 5-paper CC-BY demo DB.
* Week 2: Record a 45-second GIF + 3-minute YouTube walkthrough; write README with RAG benchmark; tag `v0.1` + Zenodo DOI.
* Week 3: Soft-launch in 2 VI/zh-TW PhD groups + 5 labmates; fix top install and API-key issues.
* Week 4: Launch on `r/PhD`, SmartPLS groups, LinkedIn, and ResearchGate; reply to issues within 24h; add user feedback to README.

## Appendix A: GitHub star outlook and success metrics (external AI answer, 2026-12-03)

Saved as Hân received it from an external AI; the numbers are that AI's estimates, not checked here.

### 1. Realistic GitHub star outlook (estimates)
Social-science researchers rarely use GitHub, so star ceilings are far lower than for developer tools. Verified comparables (late 2026): ASReview (funded university team, Nature Machine Intelligence paper) has ~1,082 stars, bibliometrix (ubiquitous in business/tourism) has ~676, PRISMA2020 has 312, litsearchr has 129, and SEMinR (SmartPLS alternative) has 79.

| Scenario (estimates) | 6 months | 1 year | 3 years |
|---|---|---|---|
| Pessimistic (quiet release, install friction) | 5-20 | 15-40 | 30-80 |
| Base (PhD/SEM outreach + JOSS paper) | 40-120 | 100-300 | 250-600 |
| Optimistic (viral Reddit/AI post + broad adoption) | 200-600 | 500-1,200 | 1,000-2,500 |

### 2. Moving from tens to 1,000+ stars
Reaching 1,000+ stars requires cross-disciplinary appeal (attracting CS/AI tinkerers beyond business PhDs), zero-friction setup, Reddit/YouTube virality, and institutional papers.

You control: Windows/Mac 1-click installer, pre-loaded demo DB, 45s README GIF, honest RAG benchmark, fast issue triage, VI/EN/zh-TW tutorials, and a JOSS submission.

You don't control: whether business PhDs create GitHub accounts, viral pickup, or commercial tools adding X -> Y extraction.

### 3. Better success metrics (1-year base targets, estimates)
- Installer downloads: 500-2,000 (most social-science users download without starring).
- Citations (Zenodo + JOSS): 5-20 in year 1; 30-100+ by year 3.
- Thesis/paper mentions: 10-30 students citing Research EZ in proposals or methods sections.
- Community signal: 15-40 real user issues and 15-50 forks.

### 4. Why similar tools fail (and how to avoid it)
- Free-API / dependency breakage (OpenRouter/Streamlit updates) -> pin versions, isolate LLM adapters, test monthly.
- Post-graduation abandonment -> keep scope locked to 4 screens; recruit 1-2 co-maintainers from early users.
- Setup drop-off -> ship a standalone Windows bundle + demo DB before requiring Python or API keys.
- AI distrust -> never compromise page-boxed quotes or honest "not enough evidence" locks.

### 5. Academic career impact and publications
GitHub stars alone rarely win Business Administration faculty jobs; hiring committees count peer-reviewed articles. Still, a cited open-source tool strongly differentiates PhD defenses, research-methods teaching, and IS/analytics applications. Convert it into three papers: (1) a software paper (JOSS), (2) a design-science/methods paper (CAIS, IJIM, BISE, or ICIS/PACIS) publishing the construct-normalization design and RAG benchmark, and (3) a substantive GenAI-tourism review/empirical paper built with Research EZ.
