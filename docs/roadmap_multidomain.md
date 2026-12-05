# Roadmap: multi-domain Research EZ Scout (post-Dec-15, ideas only)

Status: **ideas only**. Recorded on 2026-12-05 at Hân's request. Nothing here is built before the Dec 15 demo,
and the scope of the current batches does not change. The demo keeps the default Business / IS pack.

## Principle: one core engine + domain packs

The core is already discipline-neutral and is reused as is:

- the LangGraph scout flow (intake → trend → search → snowball → human-review interrupt),
- the topic-match filter (`core/scout_relevance.py`, FB-97),
- the page-linked PDF viewer (PyMuPDF) and quote grounding,
- the local SQLite store and the PRISMA 2020 log.

What differs between disciplines lives in configuration, not in new code paths. Building a generic
"one tool for everything" would compete head-on with Elicit or SciSpace; domain packs keep the focus.

| Domain | Venue ranking | Screen 2 reading card | Sources and work types |
|---|---|---|---|
| Business / Management / IS (default today) | AIS-11, UTD24, FT50, ABDC, Norway L2 | Motivation · RQ · Hypotheses and results · Limitations | `journal` (OpenAlex) |
| Computer science / AI | Top conferences (CORE A*, CCF-A) + journals | Problem · Method / architecture · Datasets and baselines · Main results · Code and limitations | `journal` + `conference` + arXiv |
| Biomedicine / Biotech / Medicine | Nature / Science / Cell, SJR Q1, Norway L2 | PICO: Population · Intervention · Comparison · Outcome · Study design · Limitations | `journal` + PubMed / Europe PMC |
| Qualitative social science / Education / Humanities | Norway L1–L2, OpenAlex Core | Thesis · Theoretical lens · Context / sample · Evidence · Limitations | `journal` + books / chapters |

## v1.5: Domain Packs

- The user picks a pack per workspace (Business/IS default; CS/AI, Biomed/PICO, General academic).
- Each pack is one JSON/YAML file that configures:
  - OpenAlex source types (for example `conference` for CS/AI instead of the hard-coded
    `primary_location.source.type:journal` filter);
  - the venue ranking (AIS-11 / FT50 / UTD24 for Business; CORE / CCF for CS; Norway L1–L2 / OpenAlex Core
    for general academic);
  - the Screen 2 reading-card schema;
  - the discipline context in `intake_prompt`.

## v2.0: Custom reading card and personal take-notes

- Users add or edit fields on the reading card (for example *Scale*, *Sample size*, *GitHub link*).
- Any sentence on a PDF page can become a personal note with tags, keeping its page number, so Screen 2
  becomes a real reading notebook and not only a view of what the AI extracted.

## v2.5: Multi-workspace, Library and discipline connectors

- Several independent projects (one workspace and filter set per topic) and a shared **Library** screen for
  every saved paper.
- Free discipline sources: arXiv / DBLP for CS, PubMed for biomedicine.
- Screen 3 synthesis modes: a meta-analysis coding sheet (Business / Biomed) and a benchmark comparison
  table (CS).

## Rule for current work

Do not build any of the above before Dec 15. When it costs nothing extra, avoid hard-coding
"IS journals only" assumptions in core functions (keep source types, rankings and card fields as data
or parameters rather than literals spread through the code).
