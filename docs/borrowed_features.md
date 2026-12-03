# Features borrowed from other literature-review tools (2026-12-03)

Hân asked an external AI which features of current tools fit Research EZ; its answer is kept here
verbatim (the claims about the tools are the external AI's, not checked by us). Logged as FB-34 to
FB-42 in `docs/feedback_backlog.md`.

## The answer, verbatim

### 9 High-Value Features to Borrow (All Verified, Zero Paid APIs)

| Tool & Feature | Why It Fits Quant Management/IS PhDs | Screen | Effort | Acceptance Test |
| --- | --- | --- | --- | --- |
| **Elicit** — *Supporting Quote + Reasoning* fields per extracted value | Lets students audit *why* AI assigned a sign or moderation role without re-reading the whole paper | 2 | **S** | Every flagged row displays verbatim quote + 1-line AI rationale |
| **Gemini Notebook** — *Clickable inline citation chips* jumping to source passage | Enables 2-second verification of Gap Cards and hypothesis claims before sending to an advisor | 3, 4 | **S** | Clicking `[Citekey, p.X]` opens that exact PDF page/quote in a drawer |
| **Consensus** — *Study Snapshot* ($N$, method) + visual *Consensus Meter* | Prevents equating an $N=80$ survey with an experiment; shows `+ / ns / -` splits at a glance | 1, 3 | **S** | Paper rows show design+$N$ badges; focal pairs render a signed vote bar |
| **scite** — *Supporting / Contrasting / Mentioning* tally badges | Separates confirming vs. conflicting studies on each proposed hypothesis path | 4 | **S** | Each hypothesis card shows exact SQLite `Support / Contrast` tallies |
| **Scholarcy** — Dedicated *Limitations & Future Work* extraction block | Author-stated limitations are the most defensible gap source on small corpora (8–30 papers) | 1, 3 | **S** | Prompt v5.1 captures page-grounded `author_gaps` on ≥90% of papers |
| **Rayyan** — *Green/Red keyword highlighting* during triage | Cuts scanning time on flagged `UNVERIFIED` or omnibus quotes | 2 | **S** | Triage viewer highlights IV, DV, and stats (`β`, `p<`, `ns`) in color |
| **ASReview** — *Exportable decision log & notes* ("humans are the oracle") | Gives thesis committees a transparent audit trail of human overrides and coding rules | 2 | **S** | 1-click CSV/JSON export logs every edit, merge, and note |
| **metaBUS / TheoryOn** — *Hierarchical taxonomy + cross-theory synonym view* | Handles jingle/jangle (TAM PEU vs. UTAUT2 EE) without destructive merges | 2, 3 | **M** | Toggling *Native vs. Family* updates counts reversibly with alias badges |
| **ORKG / Zotero** — *Duplicate detection + LaTeX/CSV/BibTeX* matrix export | Stops duplicate PDFs from inflating counts; pastes TCCM/model tables straight into drafts | 1, 4 | **S** | Duplicate DOI/hash blocked on upload; Model exports `.bib`, CSV, and Word |

---

### 3 Things These Tools Do Badly (Avoid)

1. **Paper-level flattening (Elicit, Consensus, Scholarcy):** Collapsing a study into one summary row loses per-hypothesis signs, mediators, and moderators; keep Research EZ's relationship-level rows first-class.
2. **Opaque repeatability & overconfident meters (Elicit, Consensus):** Independent tests showed Elicit's supporting quotes and reasoning varied across runs, while summary meters can mask tiny or incomparable samples—always display exact $k$, theory mismatches, and `"Not enough evidence"` locks.
3. **Silent omission via risky stopping/gating (ASReview, AI screeners):** Validation studies show automated early-stopping rules miss relevant papers inconsistently; never silently drop unconfirmed variables or hide low-confidence rows—badge them transparently instead.
