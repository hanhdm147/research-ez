# core/extract_common.py
"""Shared pieces of the extraction step: the prompt (v5: design, hypothesis list, then results), reading pages from the DB,
dropping the reference list, and reading / cleaning the model's JSON answer.
Used by core/extract.py (Gemini) and core/extract_mistral.py (Mistral).
(These lived in core/extract_groq.py before Groq was removed.)
"""

import json
import re
import sqlite3
import time
from typing import Callable, List, Optional, Tuple

from pydantic import ValidationError

from core.db import DB_PATH
from core.schema import PaperDesign, PaperInfo, PlannedHypothesis, TestedRelationship

REFERENCES_RE = re.compile(r"^\s*(references|bibliography|reference list)\s*$",
                           re.IGNORECASE | re.MULTILINE)

JSON_TEMPLATE = """{
  "citekey": "<citekey>",
  "paper_info": {"title": "...", "year": 2024, "country_or_context": "...",
                 "sample_size": "...", "main_method": "...", "base_theories": ["..."],
                 "control_variables": ["..."]},
  "paper_design": {"primary_design": "SURVEY_SEM | SURVEY_REGRESSION | EXPERIMENT | ARCHIVAL_ECONOMETRIC | CONFIGURATIONAL_QCA_NCA | META_ANALYSIS | QUALITATIVE_PROPOSITION",
                   "secondary_designs": [], "has_numbered_hypotheses": true},
  "hypotheses": [
    {"hypothesis_id": "H7a", "structural_role": "direct | mediation | moderation", "iv": "...", "dv": "...",
     "mediator": null, "moderator": null, "target_hypothesis": "H1 or null"}
  ],
  "tested_relationships": [
    {"hypothesis_id": "H1 or NA", "iv": "...", "iv_measure": "...", "dv": "...",
     "dv_measure": "...", "mediator": null, "moderator": null,
     "relation_type": "causal | associational | configurational",
     "functional_form": "linear_positive | linear_negative | not_significant | nonlinear",
     "structural_role": "direct | mediation | moderation",
     "estimator": "...", "is_main_or_robustness": "main | robustness",
     "page": 12, "quote": "exact sentence copied from that page",
     "study_id": "Study 2 or null", "conditions": "... or null", "sample": "N = 400, Prolific",
     "effect_size": "F(1, 396) = 10.58, p = .001; d = 0.69",
     "target_hypothesis": "H1 or null", "table_ref": "Table 5: PI x Habit -> BI, or null",
     "quote_type": "specific | omnibus_summary"}
  ]
}"""


PROMPT_VERSION = "v5.0"  # change when EXTRACTION_RULES change (used by the eval harness)

EXTRACTION_RULES = """WORK IN THREE STEPS, IN THIS ORDER (write the JSON keys in this order too):
A. paper_design: decide the research design from the method section.
   SURVEY_SEM = questionnaire + PLS-SEM / CB-SEM / path analysis; SURVEY_REGRESSION = questionnaire or
   survey data + OLS / logistic / hierarchical / multilevel regression or t-tests; EXPERIMENT = the
   authors manipulate a factor or randomly assign conditions (lab, online, field, vignette);
   ARCHIVAL_ECONOMETRIC = secondary / panel data (fixed effects, DiD, IV, event study);
   CONFIGURATIONAL_QCA_NCA = fsQCA / csQCA / NCA; META_ANALYSIS = pooled results of earlier studies;
   QUALITATIVE_PROPOSITION = case study, interviews, conceptual paper with propositions.
   A paper with two methods (e.g. PLS-SEM + fsQCA): the main one in primary_design, the other in
   secondary_designs.
B. hypotheses: copy EVERY hypothesis the paper states (hypothesis section, hypothesis table or model
   figure), with the paper's EXACT label. Never renumber: if the paper calls the moderations of
   personal innovativeness H7a-H7f, write H7a, H7b, ... H7f, even if another number seems more
   logical. One entry per sub-hypothesis. A moderation hypothesis names its target_hypothesis (the
   label of the direct path it moderates, or null if that path has no label). No results here.
   If the paper has no labelled hypotheses, write "hypotheses": [].
C. tested_relationships: the results, following the RULES below. A row for a hypothesis of step B
   uses the SAME hypothesis_id (and the same target_hypothesis).

RULES
1. Extract ONLY relationships that THIS paper tests with its OWN data. Do NOT extract
   findings of other studies that the paper only cites (literature review, discussion).
   Do NOT extract effects of control variables or covariates (e.g. age, gender, income,
   education, usage frequency, firm size, industry or year dummies), even when they are
   significant, unless the paper states a hypothesis or research question about them.
2. ONE row = ONE iv -> ONE dv, with at most one moderator OR one mediator.
   If a model has several DVs, several IVs or several moderators, write one row for each
   combination. Never write "A and B" or "A, B" in iv, dv or moderator.
3. Besides the main hypotheses, ALSO extract: moderation / interaction / heterogeneity
   analyses (e.g. "Treatment x Experience"), mediation analyses, subgroup results, and
   additional analyses whose results are described in the text, even when their table is
   in an (online) appendix. Checks of the main result (other samples, other estimators,
   placebo tests) are "robustness"; everything else is "main".
4. If one analysis gives different results for different DVs or groups, write separate
   rows, each with its own functional_form. Never merge a significant and a
   non-significant result into one row.
5. functional_form = what the paper FOUND, not what it hypothesized.
   direct: sign of the effect of iv on dv. moderation: sign of the interaction term
   (iv x moderator) on dv. mediation: sign of the indirect effect.
   Use "not_significant" when the paper reports no significant effect or an unsupported
   hypothesis. Use "nonlinear" for U-shaped / inverted-U effects.
6. moderator / mediator: write "Name (how it is measured)",
   e.g. "Task complexity (1 if the number of product categories in a batch is above the median)".
   Use null when there is none.
7. quote: copy ONE sentence word for word from the RESULTS (results text, table note or
   the paragraph reporting the finding) that shows this finding. Do NOT quote the
   hypothesis statement (e.g. "H1: X will positively influence Y") or the literature review.
   page: the PDF page of that sentence, taken from the '--- Page N ---' marker
   (NOT the page number printed on the article).
8. hypothesis_id: the paper's own label (H1, H2a, ...), or "NA" for analyses without one.
9. Keep the answer SHORT (a long answer is slow):
   - iv, dv: the variable name only, at most 8 words.
   - iv_measure, dv_measure, estimator, and the "(how it is measured)" part of a moderator
     or mediator: at most 15 words each. Never shorten the moderator NAME: for an
     interaction, name every moderator (e.g. "Experience x Task complexity (...)").
   - quote: at most 40 words, copied word for word as ONE continuous piece of the sentence
     (you may stop before the end of a long sentence, but never paraphrase or skip words).
   - study_id, conditions, sample, effect_size: at most 20 words each.
   - paper_info: each text field at most 20 words.
   - hypotheses: names only (no measures), at most 8 words each; table_ref: at most 15 words.
   - Write each relationship once; no text outside the JSON object.
10. Every row: study_id = the paper's own label of the study ("Study 1", "Study 2a",
   "Pilot study"), or null for a single-study paper. sample = the sample of that test
   (e.g. "N = 400, Prolific" or "684 apps"). effect_size = the test statistic, p-value and
   effect size exactly as printed (e.g. "F(1, 396) = 10.58, p = 0.001; d = 0.69" or
   "b = 0.21, SE = 0.05"); null if none is printed.
11. EXPERIMENTS AND GROUP COMPARISONS (the authors manipulate a factor, or compare a
   treated / selected group with a reference group):
   - iv = the factor, written "Factor (level A vs. level B)", e.g.
     "Help provider type (human agent vs. service robot)". Use the SAME iv name in every
     study. linear_positive = the dv is higher in level A (the level written first).
   - A factor with more than two groups: one row per group compared with the reference
     group, named after that group, e.g. "Data-rich algorithm ranking (vs. inspector
     ranking)" and "Data-poor algorithm ranking (vs. inspector ranking)"; also a row for
     a comparison between two non-reference groups when the paper tests it.
   - Groups compared on several outcomes (e.g. a table of characteristics of chosen vs.
     not chosen units): one row per outcome, significant or not.
   - relation_type = "causal"; estimator = the test used (e.g. "two-way ANOVA",
     "t-test", "PROCESS model 4", "logistic regression").
   - For EACH study and EACH dv write separate rows for: every main effect (also
     non-significant ones), every interaction (structural_role "moderation", the other
     factor as moderator), every simple effect inside one level of the other factor
     (structural_role "direct", that level in conditions, e.g. "utilitarian condition
     only"), and every mediation (indirect effect; for moderated mediation, write the
     condition where the indirect effect holds in conditions).
   - Interaction sign when the moderator is a factor with levels: linear_positive when
     the iv effect is larger (more positive) in the FIRST level of the moderator as you
     wrote it, else linear_negative, whatever dummy coding the paper used. For a
     continuous moderator, use the sign of the interaction term (rule 5).
   - conditions = the levels compared or the subgroup of this row. Do NOT extract
     manipulation checks, attention checks or pretests.
12. FEWER, CLEANER ROWS (prompt v5):
   - Write each mediation path ONLY as a mediation row (iv, mediator, dv). Do NOT write it again as
     a direct row iv -> dv, and do not split it into two direct rows. Write the direct paths
     iv -> mediator and mediator -> dv only when the paper tests them as their own hypotheses or
     paths.
   - A moderation row is the interaction (iv x moderator -> dv); never repeat the direct path for it.
   - Do NOT turn these into rows: rankings or relative importance of predictors (importance-
     performance map, ANN / neural network importance, dominance analysis, "contributes 99%"),
     explained variance (R2, f2, Q2), model fit, reliability or validity tests.
   - When the paper has numbered hypotheses, the rows follow the hypothesis list of step B: one row
     per hypothesis (per study / dv / group when the results differ, rule 4). Add a row without a
     label (hypothesis_id "NA") only for a tested path of the paper's own model that has no label.
13. EVIDENCE: read the result in the RESULTS TABLE first (hypothesis-testing / structural model /
   regression table) and write table_ref = "Table N: <row label as printed>" (null if the result is
   only in the text). Then quote the sentence that reports THIS test. If the only sentence is a
   summary of several tests (e.g. "X does not moderate the effects of the other predictors"), quote
   it, set quote_type = "omnibus_summary" and give table_ref; otherwise quote_type = "specific".
14. Control variables and covariates go in paper_info.control_variables (names only), never in
   tested_relationships.
15. If the paper tests NO relationship with its own data (literature review, research
   agenda, conceptual or methods paper), return "tested_relationships": [].
"""


def build_prompt(citekey: str, paper_text: str) -> str:
    """Prompt for one call that reads the whole paper."""
    return f"""You are an expert research assistant in Business Administration.
This is the full text of one academic paper (citekey: {citekey}).
Fill "paper_info" from the paper.

{EXTRACTION_RULES}
Return ONLY one JSON object with this structure:
{JSON_TEMPLATE.replace('<citekey>', citekey)}

PAPER TEXT:
{paper_text}"""


def load_pages(citekey: str) -> List[Tuple[int, str]]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT page_number, text FROM pages WHERE citekey = ? ORDER BY page_number",
        (citekey,),
    ).fetchall()
    conn.close()
    if not rows:
        raise ValueError(f"No pages found for citekey '{citekey}' in database.")
    return rows


def drop_references(pages: List[Tuple[int, str]]) -> List[Tuple[int, str]]:
    """Cut everything from the 'References' heading onwards (only after page 3)."""
    kept = []
    for page_num, text in pages:
        match = REFERENCES_RE.search(text) if page_num > 3 else None
        if match:
            before = text[: match.start()].strip()
            if before:
                kept.append((page_num, before))
            break
        kept.append((page_num, text))
    return kept


def parse_chunk(text: str) -> Tuple[Optional[PaperInfo], List[TestedRelationship], int]:
    """Parse one chunk answer. Bad relationships are dropped, not fatal."""
    data = json.loads(text)
    info = None
    try:
        info = PaperInfo(**data.get("paper_info", {}))
    except (ValidationError, TypeError):
        pass
    good, dropped = [], 0
    for rel in data.get("tested_relationships", []) or []:
        try:
            good.append(TestedRelationship(**rel))
        except (ValidationError, TypeError):
            dropped += 1
    return info, good, dropped


def parse_plan(text: str) -> dict:
    """Prompt v5 parts written before the rows: {"paper_design": PaperDesign | None,
    "hypotheses": [PlannedHypothesis]}. Missing or bad parts are left out, never fatal."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return {"paper_design": None, "hypotheses": []}
    design = None
    try:
        if isinstance(data.get("paper_design"), dict):
            design = PaperDesign(**data["paper_design"])
    except (ValidationError, TypeError):
        pass
    plan = []
    for h in data.get("hypotheses") or []:
        try:
            plan.append(PlannedHypothesis(**h))
        except (ValidationError, TypeError):
            pass
    return {"paper_design": design, "hypotheses": plan}


def dedupe(rels: List[TestedRelationship]) -> List[TestedRelationship]:
    seen, out = set(), []
    for r in rels:
        # Only drop EXACT repeats (same test and same quote). Rows that differ only in a
        # detail the short answer left out (e.g. a two-way vs a three-way interaction) stay.
        key = (r.iv.lower().strip(), r.dv.lower().strip(), (r.mediator or "").lower(),
               (r.moderator or "").lower(), r.functional_form, r.estimator.lower().strip(),
               r.hypothesis_id.lower().strip(), " ".join(r.quote.lower().split()),
               (r.study_id or "").lower().strip(), (r.conditions or "").lower().strip())
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def paper_text(citekey: str) -> str:
    """Whole paper without the reference list, with '--- Page N ---' markers (PDF pages)."""
    pages = drop_references(load_pages(citekey))
    return "".join(f"\n--- Page {n} ---\n{t}\n" for n, t in pages)


# ------------------------------------------------------------ progress events
# Core modules never build user-facing sentences: they send an event CODE plus values,
# and APP.py turns it into Vietnamese / English / Chinese text. The terminal gets an
# English log line for debugging.
StatusFn = Callable[[str, dict], None]


def no_status(code: str, params: dict) -> None:
    """Default callback: ignore progress events."""


def emit(on_status: StatusFn, code: str, **params) -> None:
    print(f"[extract {time.strftime('%H:%M:%S')}] {code} {params}")
    on_status(code, params)


def count_relationships_so_far(text: str) -> int:
    """Rough live count while a JSON answer is still arriving: one '"iv"' key per row."""
    return text.count('"iv"')


def input_stats(citekey: str) -> Tuple[int, int]:
    """(pages sent, estimated input tokens) for the progress display."""
    pages = drop_references(load_pages(citekey))
    chars = sum(len(t or "") for _, t in pages)
    return len(pages), int(chars / 3.5)
