"""Table auditor: counts how many relationships a results table SHOULD yield, with no API calls.

It works on one logical table (pages already joined) and runs 3 gates in order:

  Gate 1  layout integrity   broken column structure, one-column text blobs, scanned images
                             -> audit_status = MANUAL_CHECK_LAYOUT (no counting, no retry)
  Gate 2  weighted classes   REGRESSION_SEM (sub-classes REG_PANEL / SEM_PATH / EXP_ANOVA),
                             DESCRIPTIVE_CORR, MEASUREMENT_CFA, OTHER, scored on 4 signal layers
                             (A caption+notes, B column headers, C cell shapes+footer, D veto rules).
                             Anything that is not REGRESSION_SEM -> IGNORED_NON_REGRESSION.
  Gate 3  row filtering      every body row becomes STAT_SUBROW / NOTE_ROW / FOOTER_STAT_ROW /
                             SECTION_SUBHEADER / WRAPPED_LABEL_ROW / CONTROL_VAR_ROW / SUBSTANTIVE_ROW,
                             then K (expected relationships) and the band
                             [expected_rows_min, expected_rows_max] are computed per sub-class.

After extraction, judge() compares extracted_rows_count with the band and gives the verdict
(ZERO_EXTRACTED_WARNING / MISSING_ROWS_WARNING / OK, plus the OVER_EXTRACTION_CHECK flag) and
allows at most `max_targeted_retries_per_table` targeted retries per table.

Everything is returned as plain dicts (JSON friendly). Nothing is written to a database; the
queue tables (queue_state.db::table_audits) belong to the queue worker.

Input table object (what table_extractor.py is expected to produce; see docs/table_auditor.md):

    {
      "table_id": "T4", "paper_id": "Kim_2023", "page_start": 7, "page_end": 8,
      "caption": "Table 4. Hierarchical regression ...", "notes": "Note: ...",
      "source_section": "RESULTS" | "APPENDIX" | ...,
      "text_chars": 1234,                      # optional: characters found in the table region
      "header_rows": [[...super header...], [...column headers...]],
      "rows": [["label", "0.31**", ...], {"cells": [...], "y": 412.0, "height": 11.0}, ...],
      "parts": [ {table object}, ... ]         # optional instead of rows: page parts to join
    }

Rules come from config/table_auditor_rules.yaml when PyYAML is installed; otherwise the
built-in DEFAULT_RULES (identical content, checked by a test) are used.
"""

from __future__ import annotations

import copy
import math
import re
from collections import Counter
from pathlib import Path

AUDITOR_VERSION = "1.0.0"
RULES_PATH = Path(__file__).resolve().parent.parent / "config" / "table_auditor_rules.yaml"

# Verdicts (audit_status values)
MANUAL_CHECK_LAYOUT = "MANUAL_CHECK_LAYOUT"
IGNORED_NON_REGRESSION = "IGNORED_NON_REGRESSION"
MANUAL_CHECK_COUNT = "MANUAL_CHECK_COUNT"          # regression table but 0 countable rows
PENDING_EXTRACTION = "PENDING_EXTRACTION"          # band ready, waiting for extraction results
ZERO_EXTRACTED_WARNING = "ZERO_EXTRACTED_WARNING"
MISSING_ROWS_WARNING = "MISSING_ROWS_WARNING"
OK = "OK"

REGRESSION_SEM = "REGRESSION_SEM"
DESCRIPTIVE_CORR = "DESCRIPTIVE_CORR"
MEASUREMENT_CFA = "MEASUREMENT_CFA"
OTHER = "OTHER"
SUBCLASSES = ("REG_PANEL", "SEM_PATH", "EXP_ANOVA")
TARGET_CLASSES = (REGRESSION_SEM, DESCRIPTIVE_CORR, MEASUREMENT_CFA, OTHER)

ROW_TYPES = ("STAT_SUBROW", "NOTE_ROW", "FOOTER_STAT_ROW", "SECTION_SUBHEADER",
             "WRAPPED_LABEL_ROW", "CONTROL_VAR_ROW", "SUBSTANTIVE_ROW", "EMPTY_ROW")

# --------------------------------------------------------------------------------------------
# Rules (same content as config/table_auditor_rules.yaml)
# --------------------------------------------------------------------------------------------
DEFAULT_RULES = {
    "auditor_version": AUDITOR_VERSION,
    "sync_extraction_policy": {
        "include_controls": False,
        "extract_multigroup_separately": False,
        "max_targeted_retries_per_table": 1,
    },
    "layout_integrity_gate": {
        "max_column_mismatch_ratio": 0.40,
        "min_columns_required": 2,
        "min_text_chars_per_table": 40,
        "max_glued_numeric_ratio": 0.80,
    },
    "classification_thresholds": {
        "min_winning_score": 5,
        "min_margin_over_runner_up": 2,
        "numeric_density_other_cutoff": 0.25,
        "triangular_upper_empty_cutoff": 0.70,
    },
    "veto_rules": {
        "correlation_triangle_bonus": 6,
        "correlation_triangle_penalty_on_regression": -8,
        "anova_without_inferential_col_force_descriptive": True,
        "conservative_tie_favor_regression_if_stars_present": True,
        "conservative_widen_ratio": 0.10,
    },
    "class_signals": {
        "REG_PANEL": {
            "caption_keywords": ["regression", "ols", "probit", "logit", "tobit", "panel", "fixed effects",
                                 "did", "difference-in-differences", "2sls", "heckman", "robustness",
                                 "endogeneity", "hierarchical"],
            "caption_weight": 4,
            "header_keywords": ["model 1", "model 2", "(1)", "(2)", "(3)", "dv:", "dependent variable",
                                "baseline", "full model"],
            "header_weight": 3,
            "stars_with_se_weight": 4,
            "footer_keywords": ["r2", "adj. r", "r-squared", "log-likelihood", "log likelihood", "wald chi",
                                "fixed effects", "clustered se"],
            "footer_weight": 3,
        },
        "SEM_PATH": {
            "caption_keywords": ["structural model", "path coefficients", "hypothesis testing", "sem", "pls",
                                 "mediation", "indirect effect", "moderation", "process", "bootstrap"],
            "caption_weight": 4,
            "header_keywords": ["path", "hypothesis", "beta", "estimate", "t-value", "z-value", "p-value",
                                "95% ci", "llci", "ulci", "result", "supported"],
            "header_weight": 4,
            "path_shape_weight": 4,
            "footer_keywords": ["srmr", "cfi", "rmsea", "q2", "f2"],
            "footer_weight": 2,
        },
        "EXP_ANOVA": {
            "caption_keywords": ["anova", "ancova", "manova", "planned contrasts", "treatment effects",
                                 "experiment 1", "experiment 2"],
            "caption_weight": 3,
            "header_keywords": ["f-value", "f", "f(df)", "p-value", "p", "partial eta", "eta2", "contrast",
                                "condition"],
            "header_weight": 3,
            "inferential_with_groups_weight": 3,
            "group_keywords": ["condition", "group", "treatment", "control", "contrast", "vs", "versus"],
        },
        "DESCRIPTIVE_CORR": {
            "caption_keywords": ["descriptive statistics", "correlations", "correlation matrix",
                                 "summary statistics", "sample characteristics", "demographics",
                                 "respondent profile", "inter-construct"],
            "caption_weight": 5,
            "header_keywords": ["mean", "m", "sd", "s.d.", "min", "max", "median", "frequency", "%"],
            "header_weight": 4,
            "numbered_matrix_weight": 3,
        },
        "MEASUREMENT_CFA": {
            "caption_keywords": ["measurement model", "confirmatory factor analysis", "cfa", "reliability",
                                 "validity", "factor loadings", "htmt", "fornell-larcker", "discriminant",
                                 "convergent", "vif", "scale items"],
            "caption_weight": 5,
            "header_keywords": ["loading", "loadings", "fl", "cronbach's alpha", "alpha", "ca", "cr", "ave",
                                "vif", "items", "item", "htmt"],
            "header_weight": 5,
            "item_codes_weight": 4,
        },
        "OTHER": {
            "caption_keywords": ["literature review", "prior studies", "construct definitions",
                                 "operationalization", "experimental scenario", "coding scheme",
                                 "illustrative quotes", "summary of studies", "review of"],
            "caption_weight": 5,
            "header_keywords": ["author", "authors", "author(s)", "year", "definition", "source", "quote",
                                "theme", "context", "key findings"],
            "header_weight": 4,
            "low_numeric_density_weight": 6,
        },
    },
    "row_filter_patterns": {
        "stat_subrow_regex": r"^\s*([\(\[\{]\s*[-+−–]?\d*\.?\d+\s*[\)\]\}]\s*[*†]*|(se|t|z|p)\s*[=<>])",
        "footer_keywords": ["constant", "intercept", "_cons", "observations", "sample size", "r-squared", "r2",
                            "adj. r", "pseudo r", "δr2", "log likelihood", "log-likelihood", "wald chi",
                            "f-statistic", "f-stat", "aic", "bic", "fixed effects", "firm fe", "year fe",
                            "industry fe", "clustered se", "controls included", "srmr", "rmsea", "cfi",
                            "tli", "bootstrap"],
        "footer_exact_labels": ["n", "f", "r", "chi2", "df"],
        "footer_zone_triggers": ["observations", "sample size", "n", "r2", "r-squared", "adj. r",
                                 "pseudo r"],
        "footer_flag_values": ["yes", "no", "✓", "included", "y", "n"],
        "note_prefixes": ["note:", "notes:", "note.", "* p", "*p", "† p", "standard errors in parentheses",
                          "robust standard errors", "robust se", "two-tailed", "source:"],
        "section_keywords": ["panel", "step", "control", "effects", "effect", "terms", "variables", "controls",
                             "model", "stage", "direct", "indirect", "interaction", "main"],
        "control_section_keywords": ["control variables", "controls", "covariates", "control"],
        "common_control_names": ["age", "gender", "female", "male", "education", "tenure", "income",
                                 "firm size", "ln(assets)", "roa", "leverage", "industry dummy",
                                 "year dummy", "dummy"],
        "wrap_max_gap_ratio": 1.15,
    },
    "tolerance_bands": {
        "SEM_PATH": {"min_ratio": 0.85, "max_ratio": 1.15},
        "REG_PANEL_1DV": {"min_ratio": 0.85, "max_ratio": 1.15, "uncertain_control_min_ratio": 0.80},
        "REG_PANEL_MULTI_DV": {"min_ratio": 0.75, "max_ratio": 1.15},
        "EXP_ANOVA": {"min_ratio": 0.70, "max_ratio": 1.25},
    },
    "verdict": {
        "small_table_rows": 6,
        "min_shortfall_small": 1,
        "min_shortfall_large": 2,
        "over_extraction_factor": 1.5,
    },
}


def _deep_merge(base, extra):
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_rules(path=None, overrides=None):
    """Built-in rules, overlaid with the YAML file (if PyYAML is installed) and then `overrides`."""
    rules = copy.deepcopy(DEFAULT_RULES)
    yaml_path = Path(path) if path else RULES_PATH
    if yaml_path.exists():
        try:
            import yaml  # optional dependency; the built-in rules are a full copy
        except ImportError:
            yaml = None
        if yaml is not None:
            with open(yaml_path, encoding="utf-8") as fh:
                rules = _deep_merge(rules, yaml.safe_load(fh) or {})
    return _deep_merge(rules, overrides or {})


# --------------------------------------------------------------------------------------------
# Small text helpers
# --------------------------------------------------------------------------------------------
NUM_RE = re.compile(r"(?<![A-Za-z])[-−–]?(?:\d+\.\d+|\.\d+|\d+)")
STAR_RE = re.compile(r"\d\s*(\*+|†)|^\s*(\*+|†)\s*$")
YEAR_RE = re.compile(r"^\s*(19|20)\d{2}[a-z]?\s*$")
ITEM_CODE_RE = re.compile(r"^([A-Za-z]{1,6})_?(\d{1,2})$")
H_CODE_RE = re.compile(r"^h\d+[a-z]?\b")
ARROW_RE = re.compile(r"→|->|—>|×|\bx\b(?=\s)")
CI_RE = re.compile(r"\[\s*[-−–]?\d*\.?\d+\s*[,;]\s*[-−–]?\d*\.?\d+\s*\]")
NUMBERED_LABEL_RE = re.compile(r"^\s*(\d{1,2})\s*[.)]\s*\S")
GLUED_RE = re.compile(r"[A-Za-z]{2,}.*?[-−–]?\d*\.\d+.*?\s[-−–]?\d*\.\d+")
TEST_RESULT_RE = re.compile(r"\b(supported|not supported|rejected|partially supported|n\.?s\.?|yes|no)\b")


def norm(text):
    text = str(text or "").replace("²", "2").replace("β", "beta ").replace("α", "alpha").replace("η", "eta")
    text = text.replace("Δ", "δ").replace("’", "'")
    return re.sub(r"\s+", " ", text.lower()).strip()


def _kw_regex(keywords):
    parts = [re.escape(norm(k)) for k in keywords if str(k).strip()]
    if not parts:
        return re.compile(r"(?!x)x")
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(sorted(parts, key=len, reverse=True)) + r")(?![a-z0-9])")


def _has_kw(text, keywords):
    return bool(_kw_regex(keywords).search(norm(text)))


def _cell(c):
    return "" if c is None else str(c).strip()


def _is_numeric(c):
    c = _cell(c)
    return bool(c) and bool(NUM_RE.search(c)) and not YEAR_RE.match(c)


def _first_number(c):
    m = NUM_RE.search(_cell(c).replace("−", "-").replace("–", "-"))
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _has_star(c):
    return bool(STAR_RE.search(_cell(c)))


def _ffloor(x):
    return math.floor(x + 1e-9)


def _fceil(x):
    return math.ceil(x - 1e-9)


# --------------------------------------------------------------------------------------------
# Input normalisation
# --------------------------------------------------------------------------------------------
def _norm_row(row):
    if isinstance(row, dict):
        cells = [_cell(c) for c in row.get("cells", [])]
        return {"cells": cells, "y": row.get("y"), "height": row.get("height"), "merged": bool(row.get("merged"))}
    return {"cells": [_cell(c) for c in row], "y": None, "height": None, "merged": False}


def merge_parts(table):
    """Join page parts ("Table 4 (continued)") into one logical table; repeated headers are dropped."""
    parts = table.get("parts")
    if not parts:
        out = dict(table)
        out["rows"] = [_norm_row(r) for r in table.get("rows", [])]
        out["header_rows"] = [[_cell(c) for c in h] for h in table.get("header_rows", [])]
        return out
    first = parts[0]
    header_rows = [[_cell(c) for c in h] for h in (table.get("header_rows") or first.get("header_rows") or [])]
    header_keys = {tuple(norm(c) for c in h) for h in header_rows}
    rows, notes, chars = [], [], 0
    for part in parts:
        for r in part.get("rows", []):
            nr = _norm_row(r)
            if tuple(norm(c) for c in nr["cells"]) in header_keys:
                continue
            rows.append(nr)
        if part.get("notes"):
            notes.append(str(part["notes"]))
        chars += int(part.get("text_chars") or 0)
    out = {k: v for k, v in table.items() if k != "parts"}
    for key in ("table_id", "paper_id", "caption", "source_section", "page_start"):
        out.setdefault(key, first.get(key))
    out.setdefault("page_end", parts[-1].get("page_end") or parts[-1].get("page_start"))
    out.setdefault("notes", " ".join(notes))
    if chars and "text_chars" not in out:
        out["text_chars"] = chars
    out["header_rows"] = header_rows
    out["rows"] = rows
    out["merged_parts"] = len(parts)
    return out


def _n_cols(table):
    if table["header_rows"]:
        return len(table["header_rows"][-1])
    lengths = Counter(len(r["cells"]) for r in table["rows"] if r["cells"])
    return lengths.most_common(1)[0][0] if lengths else 0


def _data(row):
    return row["cells"][1:]


def _label(row):
    return row["cells"][0] if row["cells"] else ""


def _total_chars(table):
    total = len(str(table.get("caption") or ""))
    for h in table["header_rows"]:
        total += sum(len(c) for c in h)
    for r in table["rows"]:
        total += sum(len(c) for c in r["cells"])
    return total


# --------------------------------------------------------------------------------------------
# Gate 1: layout integrity
# --------------------------------------------------------------------------------------------
def check_layout(table, rules):
    g = rules["layout_integrity_gate"]
    notes = rules["row_filter_patterns"]["note_prefixes"]
    issues = []
    body_chars = sum(len(c) for r in table["rows"] for c in r["cells"]) + sum(
        len(c) for h in table["header_rows"] for c in h)
    text_chars = table.get("text_chars")
    if (text_chars is not None and int(text_chars) == 0) or body_chars == 0:
        issues.append("SCANNED_NO_TEXT_LAYER")
        return issues
    if text_chars is not None and int(text_chars) < g["min_text_chars_per_table"]:
        issues.append("TOO_LITTLE_TEXT")
    n_cols = _n_cols(table)
    if n_cols < g["min_columns_required"]:
        issues.append("SINGLE_COLUMN_TEXT")
    numeric_cells = [c for r in table["rows"] for c in r["cells"] if _is_numeric(c)]
    if numeric_cells:
        glued = sum(1 for c in numeric_cells if GLUED_RE.search(c))
        if glued / len(numeric_cells) > g["max_glued_numeric_ratio"]:
            issues.append("NUMBERS_GLUED_TO_LABELS")
    checked = mismatched = 0
    for r in table["rows"]:
        cells = r["cells"]
        nonempty = [c for c in cells if c]
        if not nonempty or r["merged"] or len(cells) == 1:
            continue                                      # merged note / caption-like row
        if len(nonempty) == 1 and cells[0]:
            continue                                      # section sub-header
        if norm(cells[0]).startswith(tuple(norm(p) for p in notes)):
            continue
        checked += 1
        if len(cells) != n_cols:
            mismatched += 1
    if checked and mismatched / checked > g["max_column_mismatch_ratio"]:
        issues.append("COLUMN_MISMATCH")
    return issues


# --------------------------------------------------------------------------------------------
# Gate 2: weighted classification
# --------------------------------------------------------------------------------------------
def _stat_subrow_like(row, stat_re):
    if _label(row):
        return False
    vals = [c for c in _data(row) if c]
    return bool(vals) and all(stat_re.search(c) for c in vals)


def detect_triangle(table, rules):
    """Correlation-style lower triangle: numbered rows x numbered columns, upper half empty."""
    header = table["header_rows"][-1] if table["header_rows"] else []
    col_of = {}
    for j, h in enumerate(header):
        if re.fullmatch(r"\s*\d{1,2}\s*", h or ""):
            col_of[int(h)] = j
    if len(col_of) < 3:
        return False
    upper = upper_empty = lower = lower_filled = 0
    numbered_rows = 0
    for r in table["rows"]:
        m = NUMBERED_LABEL_RE.match(_label(r))
        if not m:
            continue
        i = int(m.group(1))
        numbered_rows += 1
        for k, j in col_of.items():
            val = r["cells"][j] if j < len(r["cells"]) else ""
            if k > i:
                upper += 1
                upper_empty += 0 if val else 1
            elif k < i:
                lower += 1
                lower_filled += 1 if val else 0
    if numbered_rows < 3 or not upper:
        return False
    cutoff = rules["classification_thresholds"]["triangular_upper_empty_cutoff"]
    return upper_empty / upper > cutoff and (not lower or lower_filled / lower >= 0.5)


def _features(table, rules):
    rf = rules["row_filter_patterns"]
    stat_re = re.compile(rf["stat_subrow_regex"], re.I)
    header_cells = [norm(c) for h in table["header_rows"] for c in h]
    col_headers = [norm(c) for c in (table["header_rows"][-1] if table["header_rows"] else [])]
    labels = [norm(_label(r)) for r in table["rows"] if _label(r)]
    data_cells = [c for r in table["rows"] for c in _data(r) if c]
    all_cells = [c for r in table["rows"] for c in r["cells"] if c]
    numeric = [c for c in data_cells if _is_numeric(c)]
    caption_notes = norm(f"{table.get('caption') or ''} {table.get('notes') or ''}")
    notes_text = norm(table.get("notes") or "") + " " + " ".join(
        norm(_label(r)) for r in table["rows"] if norm(_label(r)).startswith(tuple(norm(p) for p in rf["note_prefixes"])))
    stars = any(_has_star(c) for c in all_cells) or "***" in " ".join(all_cells)
    inferential_header = any(re.fullmatch(r"(f|t|z|p|f-value|t-value|z-value|p-value|f\(.*\)|t\(.*\)|"
                                          r"partial eta2|eta2|sig\.?|chi2)", h) for h in col_headers)
    p_in_notes = bool(re.search(r"\bp\s*[<≤=]", notes_text + " " + caption_notes))
    return {
        "stat_re": stat_re,
        "header_text": " | ".join(header_cells),
        "col_headers": col_headers,
        "labels": labels,
        "data_cells": data_cells,
        "numeric_density": (len(numeric) / len(data_cells)) if data_cells else 0.0,
        "caption_notes": caption_notes,
        "stars": stars,
        "inferential_header": inferential_header,
        "inferential": stars or inferential_header or p_in_notes,
        "se_subrows": any(_stat_subrow_like(r, stat_re) for r in table["rows"])
                      or any(re.search(r"\d\s*[*†]*\s*\(\s*[-−]?\d*\.\d+\s*\)", c) for c in data_cells),
        "triangle": detect_triangle(table, rules),
    }


def _header_has(f, keywords):
    regex = _kw_regex(keywords)
    return any(regex.search(h) for h in f["col_headers"]) or bool(regex.search(f["header_text"]))


def _labels_have(f, keywords):
    regex = re.compile(r"^(?:" + "|".join(re.escape(norm(k)) for k in keywords) + r")(?![a-z])")
    return any(regex.search(lab) for lab in f["labels"])


def score_table(table, rules, f=None):
    """Scores per sub-class / class with the signals that fired (for explanation and tests)."""
    f = f or _features(table, rules)
    sig = rules["class_signals"]
    veto = rules["veto_rules"]
    scores, fired = {}, {}

    def add(cls, name, points):
        scores[cls] = scores.get(cls, 0) + points
        fired.setdefault(cls, []).append(f"{name}:{points:+d}")

    for cls in (*SUBCLASSES, DESCRIPTIVE_CORR, MEASUREMENT_CFA, OTHER):
        scores[cls] = 0
        s = sig[cls]
        if _has_kw(f["caption_notes"], s["caption_keywords"]):
            add(cls, "A_caption", s["caption_weight"])
        if _header_has(f, s["header_keywords"]):
            add(cls, "B_headers", s["header_weight"])

    # Layer C / D per class
    s = sig["REG_PANEL"]
    if f["stars"] and f["se_subrows"]:
        add("REG_PANEL", "C_stars_with_se", s["stars_with_se_weight"])
    if _labels_have(f, s["footer_keywords"]):
        add("REG_PANEL", "C_footer", s["footer_weight"])

    s = sig["SEM_PATH"]
    path_rows = sum(1 for lab in f["labels"] if ARROW_RE.search(lab) or H_CODE_RE.match(lab))
    supported_col = any(re.search(r"\b(supported|result|decision)\b", h) for h in f["col_headers"])
    ci_cells = any(CI_RE.search(c) for c in f["data_cells"])
    hypothesis_summary = path_rows >= 2 and (supported_col or any(TEST_RESULT_RE.search(norm(c)) for c in f["data_cells"]))
    if path_rows >= 2 or supported_col or ci_cells:
        add("SEM_PATH", "C_path_shape", s["path_shape_weight"])
    if _labels_have(f, s["footer_keywords"]) or _has_kw(f["caption_notes"], s["footer_keywords"]):
        add("SEM_PATH", "C_fit_footer", s["footer_weight"])

    s = sig["EXP_ANOVA"]
    groups = _header_has(f, s["group_keywords"]) or any(_has_kw(lab, s["group_keywords"]) for lab in f["labels"])
    if (f["inferential_header"] or f["stars"]) and groups:
        add("EXP_ANOVA", "C_inferential_with_groups", s["inferential_with_groups_weight"])

    s = sig["DESCRIPTIVE_CORR"]
    numbered_cols = {int(h) for h in f["col_headers"] if re.fullmatch(r"\d{1,2}", h)}
    if len(numbered_cols) >= 3 and numbered_cols == set(range(1, max(numbered_cols) + 1)):
        if "B_headers" not in " ".join(fired.get(DESCRIPTIVE_CORR, [])):
            add(DESCRIPTIVE_CORR, "B_numbered_columns", s["header_weight"])
        numbered_labels = sum(1 for r in table["rows"] if NUMBERED_LABEL_RE.match(_label(r)))
        idx = [j for j, h in enumerate(f["col_headers"]) if re.fullmatch(r"\d{1,2}", h)]
        vals = [_first_number(r["cells"][j]) for r in table["rows"] for j in idx
                if j < len(r["cells"]) and _is_numeric(r["cells"][j])]
        in_range = [v for v in vals if v is not None and -1.0 <= v <= 1.0]
        if numbered_labels >= 3 and vals and len(in_range) / len(vals) >= 0.8:
            add(DESCRIPTIVE_CORR, "C_numbered_matrix", s["numbered_matrix_weight"])
    if f["triangle"]:
        add(DESCRIPTIVE_CORR, "D_triangle_bonus", veto["correlation_triangle_bonus"])
        for sub in SUBCLASSES:
            add(sub, "D_triangle_penalty", veto["correlation_triangle_penalty_on_regression"])

    s = sig["MEASUREMENT_CFA"]
    codes = [ITEM_CODE_RE.match(_label(r).strip()) for r in table["rows"] if _label(r)]
    codes = [m.group(1).upper() for m in codes if m]
    repeated = sum(n for n in Counter(codes).values() if n >= 2)
    dv_marker = _header_has(f, ["dependent variable", "dv:", "model 1"])
    if repeated >= 4 and repeated >= 0.5 * max(1, len(f["labels"])) and not dv_marker:
        add(MEASUREMENT_CFA, "C_item_codes", s["item_codes_weight"])

    s = sig["OTHER"]
    if f["numeric_density"] < rules["classification_thresholds"]["numeric_density_other_cutoff"] and not hypothesis_summary:
        add(OTHER, "C_low_numeric_density", s["low_numeric_density_weight"])

    return scores, fired, {"hypothesis_summary": hypothesis_summary}


def classify(table, rules, f=None):
    f = f or _features(table, rules)
    scores, fired, extra = score_table(table, rules, f)
    th = rules["classification_thresholds"]
    veto = rules["veto_rules"]
    sub_scores = {k: scores[k] for k in SUBCLASSES}
    subclass = max(SUBCLASSES, key=lambda k: (sub_scores[k], -SUBCLASSES.index(k)))
    class_scores = {REGRESSION_SEM: sub_scores[subclass], DESCRIPTIVE_CORR: scores[DESCRIPTIVE_CORR],
                    MEASUREMENT_CFA: scores[MEASUREMENT_CFA], OTHER: scores[OTHER]}
    ranked = sorted(TARGET_CLASSES, key=lambda k: (-class_scores[k], TARGET_CLASSES.index(k)))
    top, second = ranked[0], ranked[1]
    margin = class_scores[top] - class_scores[second]
    confident = class_scores[top] >= th["min_winning_score"] and margin >= th["min_margin_over_runner_up"]
    winner, widened, reason = top, False, "clear_winner" if confident else "no_clear_winner"

    if not confident and veto["conservative_tie_favor_regression_if_stars_present"] and f["inferential"]:
        pair = {top, second}
        if REGRESSION_SEM in pair and (OTHER in pair or class_scores[top] < th["min_winning_score"]):
            winner, widened, reason = REGRESSION_SEM, True, "conservative_tie_regression"

    # EXP_ANOVA block: only Mean / SD and no inferential column -> descriptive
    mean_sd = _header_has(f, ["mean", "m"]) and _header_has(f, ["sd", "s.d.", "std"])
    if (veto["anova_without_inferential_col_force_descriptive"] and winner == REGRESSION_SEM
            and mean_sd and not f["inferential_header"] and not f["stars"]):
        winner, widened, reason = DESCRIPTIVE_CORR, False, "anova_block_mean_sd_only"

    # Triangle hybrid (correlation + CR/AVE): never a regression table
    if f["triangle"] and winner == REGRESSION_SEM:
        winner, widened, reason = DESCRIPTIVE_CORR, False, "triangle_veto"

    return {
        "table_class": winner,
        "table_subclass": subclass if winner == REGRESSION_SEM else None,
        "class_scores": class_scores,
        "subclass_scores": sub_scores,
        "signals": fired,
        "classification_confident": confident,
        "classification_reason": reason,
        "widened_tolerance": widened,
        "correlation_triangle": f["triangle"],
        "hypothesis_summary": extra["hypothesis_summary"],
        "numeric_density": round(f["numeric_density"], 3),
    }


# --------------------------------------------------------------------------------------------
# Gate 3: row filtering and expected rows
# --------------------------------------------------------------------------------------------
def _starts_with_kw(label, keywords):
    lab = norm(label)
    return any(re.match(re.escape(norm(k)) + r"(?![a-z])", lab) for k in keywords)


def _is_footer_label(label, rf):
    lab = norm(label).rstrip(":")
    lab_simple = re.sub(r"[\s.]+$", "", lab)
    if lab_simple in {norm(x) for x in rf["footer_exact_labels"]}:
        return True
    if re.fullmatch(r"n\s*\(.*\)", lab_simple):
        return True
    return _starts_with_kw(lab, rf["footer_keywords"])


def _is_footer_trigger(label, rf):
    lab = re.sub(r"[\s.:]+$", "", norm(label))
    if lab == "n" or re.fullmatch(r"n\s*\(.*\)", lab):
        return True
    return _starts_with_kw(lab, [k for k in rf["footer_zone_triggers"] if k != "n"])


def _has_values(row):
    return any(c for c in _data(row))


def _valid_result(c):
    c = _cell(c)
    return _is_numeric(c) or bool(TEST_RESULT_RE.search(norm(c))) or c in {"—", "–", "-", "n.s."}


def _looks_wrapped(row, nxt, rf):
    """Row with label and no values, continued by the next row (label + numbers)."""
    if nxt is None or not _label(nxt) or not _has_values(nxt):
        return False
    if _starts_with_kw(_label(row), rf["section_keywords"]) or norm(_label(row)).endswith(":"):
        return False
    filled = sum(1 for c in _data(nxt) if c)
    if filled < max(1, len(_data(nxt)) // 2):
        return False
    if row.get("y") is not None and nxt.get("y") is not None:
        height = row.get("height") or nxt.get("height")
        if height:
            return abs(float(nxt["y"]) - float(row["y"])) < rf["wrap_max_gap_ratio"] * float(height)
    lab, nl = _label(row).rstrip(), _label(nxt).lstrip()
    return (nl[:1].islower() or lab.endswith(("-", "/", ",", "→", "->", "×", "("))
            or norm(lab).endswith((" and", " of", " in", " on", " to", " with", " the", " x")))


def _model_columns(col_headers):
    return [j for j, h in enumerate(col_headers) if re.match(r"(model|step)\s*\d+|\(\d+\)$", h)]


def filter_rows(table, rules, include_controls=None):
    """Label every body row. Returns (row_records, summary)."""
    rf = rules["row_filter_patterns"]
    if include_controls is None:
        include_controls = rules["sync_extraction_policy"]["include_controls"]
    stat_re = re.compile(rf["stat_subrow_regex"], re.I)
    col_headers = [norm(c) for c in (table["header_rows"][-1] if table["header_rows"] else [])]
    model_cols = _model_columns(col_headers)
    note_prefixes = tuple(norm(p) for p in rf["note_prefixes"])
    rows = table["rows"]
    last_value_row = max((i for i, r in enumerate(rows) if _has_values(r)), default=-1)

    records = []
    current_panel, control_zone, in_footer, carry_label = None, False, False, None
    i = 0
    while i < len(rows):
        row = dict(rows[i])
        if carry_label is not None:                 # second half of a wrapped label
            row["cells"] = [f"{carry_label} {_label(row)}".strip()] + _data(row)
            carry_label = None
        label = _label(row)
        nlabel = norm(label)
        rec = {"index": i, "label": label, "panel": current_panel}
        nonempty = [c for c in row["cells"] if c]

        if not nonempty:
            rec["type"] = "EMPTY_ROW"
        elif _stat_subrow_like(row, stat_re):
            rec["type"] = "STAT_SUBROW"
        elif (nlabel.startswith(note_prefixes) or row.get("merged")
              or (len(row["cells"]) == 1 and len(label) > 30 and i > last_value_row)):
            rec["type"] = "NOTE_ROW"
        elif label and not _has_values(row) and not (i + 1 < len(rows) and _looks_wrapped(row, rows[i + 1], rf)):
            rec["type"] = "SECTION_SUBHEADER"
            current_panel = label
            control_zone = _has_kw(label, rf["control_section_keywords"])
            in_footer = False
            rec["panel"] = current_panel
        elif label and not _has_values(row):
            rec["type"] = "WRAPPED_LABEL_ROW"
            carry_label = label
        elif in_footer or _is_footer_label(label, rf) or (
                _has_values(row) and all(norm(c) in {norm(v) for v in rf["footer_flag_values"]}
                                         for c in _data(row) if c)):
            rec["type"] = "FOOTER_STAT_ROW"
            if _is_footer_trigger(label, rf):
                in_footer = True
        else:
            vals = [j for j, c in enumerate(row["cells"]) if j > 0 and c]
            certain_control = control_zone or (
                len(model_cols) >= 2 and vals and all(j == model_cols[0] for j in vals))
            name_control = _starts_with_kw(label, rf["common_control_names"]) or nlabel in {
                norm(n) for n in rf["common_control_names"]}
            if not any(_valid_result(c) for c in _data(row)):
                rec["type"] = "EMPTY_ROW"
            elif certain_control:
                rec["type"] = "CONTROL_VAR_ROW"
                rec["control"] = "certain"
            elif name_control:
                rec["type"] = "CONTROL_VAR_ROW"
                rec["control"] = "uncertain"
            else:
                rec["type"] = "SUBSTANTIVE_ROW"
            rec["cells"] = row["cells"]
        records.append(rec)
        i += 1

    counted = []
    uncertain = 0
    for rec in records:
        if rec["type"] == "SUBSTANTIVE_ROW":
            counted.append(rec)
        elif rec["type"] == "CONTROL_VAR_ROW":
            if include_controls:
                counted.append(rec)
            elif rec.get("control") == "uncertain":
                counted.append(rec)         # kept in K, but lowers the minimum (U)
                uncertain += 1
    summary = {
        "row_type_counts": dict(Counter(r["type"] for r in records)),
        "substantive_rows": sum(1 for r in records if r["type"] == "SUBSTANTIVE_ROW"),
        "control_rows_detected": sum(1 for r in records if r["type"] == "CONTROL_VAR_ROW"),
        "uncertain_control_rows": uncertain,
        "counted_rows": counted,
        "notes_memory": [r["label"] for r in records if r["type"] == "NOTE_ROW"],
    }
    return records, summary


def dv_groups(table):
    """Map data column index -> dependent-variable group, from super headers or repeated 'Model 1'."""
    if not table["header_rows"]:
        return {}
    n = len(table["header_rows"][-1])
    for header in table["header_rows"][:-1]:
        filled, last = {}, ""
        for j in range(1, n):
            val = header[j].strip() if j < len(header) else ""
            last = val or last
            if last:
                filled[j] = last
        if len(set(filled.values())) >= 2:
            return filled
    cols = [norm(c) for c in table["header_rows"][-1]]
    starts = [j for j, h in enumerate(cols) if j > 0 and re.match(r"(model|step)\s*1\b", h)]
    if len(starts) >= 2:
        groups, g = {}, 0
        for j in range(1, n):
            if j in starts:
                g += 1
            if g:
                groups[j] = f"group_{g}"
        return groups
    return {}


def _band(k, band, widen=0.0, min_base=None):
    if k <= 0:
        return 0, 0
    base = k if min_base is None else max(0, min_base)
    lo = max(1, _ffloor((band["min_ratio"] - widen) * base))
    hi = _fceil((band["max_ratio"] + widen) * k)
    return lo, max(hi, lo)


def expected_rows(table, cls, summary, rules):
    sub = cls["table_subclass"]
    bands = rules["tolerance_bands"]
    widen = rules["veto_rules"]["conservative_widen_ratio"] if cls["widened_tolerance"] else 0.0
    counted = summary["counted_rows"]
    groups = dv_groups(table)
    info = {"dv_groups": sorted(set(groups.values())), "d_unique": max(1, len(set(groups.values())))}

    def per_group_k(recs):
        k = 0
        for rec in recs:
            cells = rec.get("cells", [])
            for g in set(groups.values()):
                cols = [j for j, name in groups.items() if name == g]
                if any(j < len(cells) and _valid_result(cells[j]) for j in cols):
                    k += 1
        return k

    if sub == "SEM_PATH":
        if rules["sync_extraction_policy"]["extract_multigroup_separately"] and len(set(groups.values())) >= 2:
            k = per_group_k(counted)
            info["band_name"] = "SEM_PATH_MULTIGROUP"
        else:
            k = len(counted)
            info["band_name"] = "SEM_PATH"
        lo, hi = _band(k, bands["SEM_PATH"], widen)
    elif sub == "EXP_ANOVA":
        col_headers = [norm(c) for c in (table["header_rows"][-1] if table["header_rows"] else [])]
        inf_cols = [j for j, h in enumerate(col_headers)
                    if re.fullmatch(r"(f|t|z|p|f-value|t-value|p-value|f\(.*\)|t\(.*\)|partial eta2|eta2|"
                                    r"difference|diff\.?|contrast|mean difference)", h)]
        def inferential(rec):
            cells = rec.get("cells", [])
            return (any(_has_star(c) for c in cells)
                    or any(j < len(cells) and _is_numeric(cells[j]) for j in inf_cols)
                    or bool(re.search(r"\b(vs\.?|versus|difference|contrast)\b", norm(rec["label"]))))
        k = sum(1 for rec in counted if inferential(rec))
        info["band_name"] = "EXP_ANOVA"
        lo, hi = _band(k, bands["EXP_ANOVA"], widen)
    else:  # REG_PANEL
        if len(set(groups.values())) >= 2:
            k = per_group_k(counted)
            info["band_name"] = "REG_PANEL_MULTI_DV"
            lo, hi = _band(k, bands["REG_PANEL_MULTI_DV"], widen)
        else:
            k = len(counted)
            u = summary["uncertain_control_rows"]
            band = bands["REG_PANEL_1DV"]
            if u:
                info["band_name"] = "REG_PANEL_1DV_UNCERTAIN_CONTROLS"
                lo, hi = _band(k, {"min_ratio": band["uncertain_control_min_ratio"],
                                   "max_ratio": band["max_ratio"]}, widen, min_base=k - u)
            else:
                info["band_name"] = "REG_PANEL_1DV"
                lo, hi = _band(k, band, widen)
    info.update({"base_k": k, "expected_rows_min": lo, "expected_rows_max": hi})
    return info


# --------------------------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------------------------
def audit_table(table, rules=None, include_controls=None):
    """Run gates 1-3 on one table. Returns a JSON-friendly dict (no database writes)."""
    rules = rules or load_rules()
    if include_controls is None:
        include_controls = rules["sync_extraction_policy"]["include_controls"]
    t = merge_parts(table)
    result = {
        "table_id": t.get("table_id"),
        "paper_id": t.get("paper_id"),
        "caption": t.get("caption"),
        "page_start": t.get("page_start"),
        "page_end": t.get("page_end"),
        "source_section": t.get("source_section"),
        "merged_parts": t.get("merged_parts", 1),
        "auditor_version": rules.get("auditor_version", AUDITOR_VERSION),
        "include_controls": bool(include_controls),
        "layout_issues": [],
        "table_class": None,
        "table_subclass": None,
        "expected_rows_min": None,
        "expected_rows_max": None,
        "base_k": None,
        "targeted_retry_eligible": False,
    }
    issues = check_layout(t, rules)
    result["layout_issues"] = issues
    if issues:
        result["audit_status"] = MANUAL_CHECK_LAYOUT
        return result

    cls = classify(t, rules)
    result.update(cls)
    if cls["table_class"] != REGRESSION_SEM:
        result["audit_status"] = IGNORED_NON_REGRESSION
        return result

    records, summary = filter_rows(t, rules, include_controls)
    band = expected_rows(t, cls, summary, rules)
    result.update({k: v for k, v in summary.items() if k != "counted_rows"})
    result.update(band)
    result["row_types"] = [r["type"] for r in records]
    if band["base_k"] <= 0:
        result["audit_status"] = MANUAL_CHECK_COUNT
        return result
    result["audit_status"] = PENDING_EXTRACTION
    result["targeted_retry_eligible"] = True
    return result


def judge(audit, extracted_rows_count, targeted_retry_used=0, rules=None):
    """Verdict after extraction. Never allows more than max_targeted_retries_per_table retries."""
    rules = rules or load_rules()
    v = rules["verdict"]
    max_retries = int(rules["sync_extraction_policy"]["max_targeted_retries_per_table"])
    used = int(targeted_retry_used or 0)
    out = {
        "table_id": audit.get("table_id"),
        "extracted_rows_count": int(extracted_rows_count),
        "expected_rows_min": audit.get("expected_rows_min"),
        "expected_rows_max": audit.get("expected_rows_max"),
        "shortfall": 0,
        "over_extraction_check": False,
        "audit_warning_increment": 0,
        "targeted_retry_allowed": False,
        "targeted_retry_used": used,
    }
    if audit.get("table_class") != REGRESSION_SEM or audit.get("audit_status") in (
            MANUAL_CHECK_LAYOUT, IGNORED_NON_REGRESSION, MANUAL_CHECK_COUNT):
        out["audit_status"] = audit.get("audit_status")
        return out
    lo, hi = int(audit["expected_rows_min"]), int(audit["expected_rows_max"])
    n = int(extracted_rows_count)
    can_retry = used < max_retries
    if n == 0 and lo >= 1:
        out.update(audit_status=ZERO_EXTRACTED_WARNING, shortfall=lo, audit_warning_increment=1,
                   targeted_retry_allowed=can_retry)
    elif 0 < n < lo:
        shortfall = lo - n
        need = v["min_shortfall_small"] if (audit.get("base_k") or 0) < v["small_table_rows"] else v["min_shortfall_large"]
        if shortfall >= need:
            out.update(audit_status=MISSING_ROWS_WARNING, shortfall=shortfall, audit_warning_increment=1,
                       targeted_retry_allowed=can_retry)
        else:
            out.update(audit_status=OK, shortfall=shortfall)
    else:
        out["audit_status"] = OK
        if n > _fceil(v["over_extraction_factor"] * hi):
            out["over_extraction_check"] = True
    if out["targeted_retry_allowed"]:
        out["targeted_retry_used"] = used + 1        # the caller runs exactly this one retry
    return out


def audit_paper(tables, extracted_counts=None, rules=None, include_controls=None):
    """Audit every table of one paper; optional {table_id: extracted_rows_count} adds verdicts."""
    rules = rules or load_rules()
    out = []
    for table in tables:
        audit = audit_table(table, rules, include_controls)
        if extracted_counts is not None and audit.get("table_id") in extracted_counts:
            audit["verdict"] = judge(audit, extracted_counts[audit["table_id"]], 0, rules)
        out.append(audit)
    return out
