"""Tests for the direct / indirect / total effect separation (core/effect_classifier.py,
core/effect_store.py, core/effect_contradictions.py). No AI, no network; made-up data with
known answers in a temporary main database + a temporary sidecar store.

Run from the project root:
    python -m pytest tests/test_effect_separation.py -q

Made-up papers (all rows approved; constructs confirmed, polarity +1):
  P1_2020  competitive mediation: Transparency -> Trust direct effect NEGATIVE (c'), indirect
           effect via Understanding POSITIVE; a path Transparency -> Understanding +, b path
           Understanding -> Trust +.                -> SUPPRESSION_MECHANISM, no contradiction
  P2_2021  Accuracy -> Reliance direct effect POSITIVE
  P3_2022  Accuracy -> Reliance direct effect NEGATIVE  -> TRUE_CONTRADICTION (direct layer)
  P2/P3    Workload -> Errors, plain rows, + and -       -> TRUE_CONTRADICTION (total layer)
  P4_2022  full mediation: Explanation -> Adoption direct effect not significant, indirect via
           Perceived usefulness positive               -> CONSISTENT, pattern INDIRECT_ONLY
  P2/P5    Autonomy -> Performance indirect + via Motivation (P2), - via Workload (P5)
                                                        -> MEDIATOR_DIVERGENCE
  P5_2023  "Feedback impacts satisfaction" (no cue)    -> UNSPECIFIED, never guessed as DIRECT
"""

import sqlite3
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.db as db  # noqa: E402
from core import effect_classifier as ec  # noqa: E402
from core import effect_contradictions as ecd  # noqa: E402
from core import effect_store as es  # noqa: E402
from core.graph import build_tests  # noqa: E402
from core.normalize import var_key  # noqa: E402

YEARS = {"P1_2020": 2020, "P2_2021": 2021, "P3_2022": 2022, "P4_2022": 2022, "P5_2023": 2023}


def rel(citekey, row, iv, dv, form, quote, role="direct", mediator=None, moderator=None, page=None):
    return {"citekey": citekey, "row_no": row, "iv": iv, "iv_measure": "", "dv": dv, "dv_measure": "",
            "functional_form": form, "structural_role": role, "mediator": mediator, "moderator": moderator,
            "estimator": "OLS", "is_main_or_robustness": "main", "relation_type": "causal",
            "page": page or 5 + row, "quote": quote, "verify_status": "VERIFIED", "approved": 1,
            "hypothesis_id": "NA"}


POS, NEG, NS = "linear_positive", "linear_negative", "not_significant"
RELS = [
    # P1: competitive mediation inside one paper
    rel("P1_2020", 1, "Transparency", "Trust", NEG,
        "The direct effect of transparency on trust was negative (c' = -0.15, p < .05)."),
    rel("P1_2020", 2, "Transparency", "Trust", POS,
        "The indirect effect through understanding was positive (ab = 0.30, 95% CI [0.12, 0.48]).",
        role="mediation", mediator="Understanding (comprehension quiz score)"),
    rel("P1_2020", 3, "Transparency", "Understanding", POS, "Transparency increased understanding (a = 0.52)."),
    rel("P1_2020", 4, "Understanding", "Trust", POS, "Understanding increased trust (b = 0.58)."),
    # P2 / P3: true contradiction in the direct layer, and in the total (plain) layer
    rel("P2_2021", 1, "Accuracy", "Reliance", POS, "The direct effect of accuracy on reliance was positive."),
    rel("P3_2022", 1, "Accuracy", "Reliance", NEG, "The direct effect of accuracy on reliance was negative."),
    rel("P2_2021", 2, "Workload", "Errors", POS, "Higher workload led to more errors (beta = 0.21)."),
    rel("P3_2022", 2, "Workload", "Errors", NEG, "Workload reduced errors (beta = -0.18)."),
    # P4: full mediation
    rel("P4_2022", 1, "Explanation", "Adoption", NS,
        "The direct effect of explanation on adoption became non-significant once usefulness was added."),
    rel("P4_2022", 2, "Explanation", "Adoption", POS,
        "Perceived usefulness mediated the effect of explanation on adoption (indirect effect = 0.21).",
        role="mediation", mediator="Perceived usefulness (4-item scale)"),
    # mediator divergence across papers
    rel("P2_2021", 3, "Autonomy", "Performance", POS, "The indirect effect via motivation was positive.",
        role="mediation", mediator="Motivation (self-report)"),
    rel("P5_2023", 1, "Autonomy", "Performance", NEG, "The indirect effect via workload was negative.",
        role="mediation", mediator="Workload (NASA-TLX)"),
    # ambiguous quote
    rel("P5_2023", 2, "Feedback", "Satisfaction", POS, "Feedback impacts satisfaction."),
    # moderation row (never counted)
    rel("P5_2023", 3, "Feedback", "Satisfaction", POS, "The interaction was positive.", role="moderation",
        moderator="Expertise (years)"),
]
CONSTRUCTS = ["Transparency", "Trust", "Understanding", "Accuracy", "Reliance", "Workload", "Errors",
              "Explanation", "Adoption", "Perceived usefulness", "Autonomy", "Performance", "Motivation",
              "Feedback", "Satisfaction", "Expertise"]


def make_main_db(path: Path, rels=RELS) -> None:
    old = db.DB_PATH
    db.DB_PATH = str(path)
    try:
        db.init_db()
    finally:
        db.DB_PATH = old
    conn = sqlite3.connect(path)
    with conn:
        for ck, y in YEARS.items():
            conn.execute("INSERT INTO papers (citekey, year) VALUES (?, ?)", (ck, y))
        for r in rels:
            cols = [k for k in r]
            conn.execute(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                         [r[k] for k in cols])
        for name in CONSTRUCTS:
            conn.execute("INSERT INTO variables (var_key, raw_name, measure, construct, polarity, status) "
                         "VALUES (?, ?, '', ?, 1, 'confirmed')", (var_key(name, ""), name, name))
    conn.close()


@pytest.fixture()
def paths(tmp_path):
    main = tmp_path / "research_gap.db"
    make_main_db(main)
    return main, tmp_path / "research_gap_effects.db"


def _labels_from(rels=RELS):
    return {(lab["citekey"], lab["row_no"]): lab for lab in ec.classify_rows(rels)}


def _cells(rels=RELS):
    variables = {var_key(n, ""): {"var_key": var_key(n, ""), "raw_name": n, "measure": "", "construct": n,
                                  "polarity": 1, "status": "confirmed"} for n in CONSTRUCTS}
    tests, _ = build_tests(rels, variables, YEARS)
    return ecd.analyze_cells(tests, ecd.labels_for_rows(rels), variables)


# ------------------------------------------------------------------ classifier
def test_classifier_labels():
    lab = _labels_from()
    assert lab[("P1_2020", 1)]["effect_type"] == "DIRECT"
    assert lab[("P1_2020", 2)]["effect_type"] == "INDIRECT"
    assert lab[("P1_2020", 2)]["mediator"].startswith("Understanding")
    assert lab[("P4_2022", 1)]["effect_type"] == "DIRECT"
    assert lab[("P5_2023", 2)]["effect_type"] == "UNSPECIFIED"          # scenario 5: no guess
    assert lab[("P5_2023", 2)]["context"] == "no_mediation_in_paper"
    assert lab[("P5_2023", 3)]["effect_type"] == "MODERATION"
    # a and b paths are plain effects of other pairs
    assert lab[("P1_2020", 3)]["effect_type"] == "UNSPECIFIED"


@pytest.mark.parametrize("quote, role, mediator, expected", [
    ("The total effect of X on Y was significant (c = 0.40).", "direct", None, "TOTAL"),
    ("The overall effect was positive.", "direct", None, "TOTAL"),
    ("After controlling for the mediator, X still predicted Y.", "direct", None, "DIRECT"),
    ("The c' path was not significant.", "direct", None, "DIRECT"),
    ("A Sobel test confirmed the effect.", "mediation", "M (scale)", "INDIRECT"),
    ("The direct effect remained significant (b = 0.2).", "mediation", "M (scale)", "DIRECT"),
    ("X was positively associated with Y.", "mediation", "M (scale)", "INDIRECT"),
    ("X increased Y through a survey of 300 workers.", "direct", None, "UNSPECIFIED"),
    ("The indirect effect was significant while the direct effect was not.", "direct", None, "DIRECT"),
])
def test_quote_cues(quote, role, mediator, expected):
    lab = ec.classify_row(rel("Q", 1, "X", "Y", POS, quote, role=role, mediator=mediator))
    assert lab["effect_type"] == expected, lab


def test_c_or_c_prime_needs_review():
    """A cue-less direct row in a paper that tests a mediator for the same pair: never guessed."""
    rows = [rel("S", 1, "X", "Y", POS, "X predicted Y (beta = 0.3)."),
            rel("S", 2, "X", "Y", POS, "M carried the effect.", role="mediation", mediator="M (scale)")]
    lab = ec.classify_rows(rows)[0]
    assert lab["effect_type"] == "UNSPECIFIED" and lab["needs_review"] and lab["reason_code"] == "c_or_c_prime"
    # the same with only a and b paths (an SEM with X -> M, M -> Y, X -> Y)
    rows = [rel("S", 1, "X", "Y", POS, "X predicted Y."), rel("S", 2, "X", "M", POS, "X predicted M."),
            rel("S", 3, "M", "Y", POS, "M predicted Y.")]
    assert ec.classify_rows(rows)[0]["reason_code"] == "c_or_c_prime"


# ------------------------------------------------------------------ the 6 scenarios
def test_scenario_1_competitive_mediation_is_suppression_not_conflict():
    c = _cells()[("Transparency", "Trust")]
    assert c["status"] == "SUPPRESSION_MECHANISM"
    assert not c["contradictions"]
    assert c["naive_pos_and_neg"]                                 # today's pooled count shows + and -
    pats = [p for p in c["patterns"] if p["indirect_source"] == "INDIRECT_ROW"]
    assert [p["pattern"] for p in pats] == ["COMPETITIVE"]
    assert c["direct"]["neg"] == 1 and c["indirect"]["Understanding"]["pos"] == 1
    assert ("effsep_suppression", {"citekey": "P1_2020", "mediator": "Understanding", "scope": "within_paper",
                                   "pattern": "COMPETITIVE"}) in ecd.effect_events(c)


def test_scenario_2_true_contradiction_in_direct_layer():
    cells = _cells()
    c = cells[("Accuracy", "Reliance")]
    assert c["status"] == "TRUE_CONTRADICTION"
    assert c["contradictions"] == [{"layer": "direct", "papers_pos": ["P2_2021"], "papers_neg": ["P3_2022"]}]
    t = cells[("Workload", "Errors")]
    assert t["status"] == "TRUE_CONTRADICTION" and t["contradictions"][0]["layer"] == "total"


def test_scenario_3_full_mediation_counts_apart():
    c = _cells()[("Explanation", "Adoption")]
    assert c["status"] == "CONSISTENT"
    assert (c["direct"]["ns"], c["direct"]["n"]) == (1, 1)
    assert c["indirect"]["Perceived usefulness"]["pos"] == 1
    assert [p["pattern"] for p in c["patterns"]] == ["INDIRECT_ONLY"]
    assert c["naive_status"] == "mixed"                           # was shown as ⚡ before
    assert any(code == "effsep_naive_changed" for code, _ in ecd.effect_events(c))


def test_scenario_4_two_mediators_are_not_a_contradiction():
    c = _cells()[("Autonomy", "Performance")]
    assert c["status"] == "MEDIATOR_DIVERGENCE"
    assert not c["contradictions"]
    assert c["mediator_divergence"] == {"mediators_pos": ["Motivation"], "mediators_neg": ["Workload"]}


def test_scenario_5_ambiguous_quote_unspecified():
    c = _cells()[("Feedback", "Satisfaction")]
    assert c["direct"]["n"] == 0 and c["total"]["n"] == 1        # plain effect, no mediator in the paper
    assert c["rows"][0]["effect_type"] == "UNSPECIFIED"
    assert len(c["rows"]) == 1                                    # moderation row not counted


def test_scenario_6_manual_override_survives_resync_and_reextract(paths):
    main, store = paths
    es.sync_from_db(str(main), str(store))
    rid = sqlite3.connect(main).execute(
        "SELECT id FROM relationships WHERE citekey = 'P5_2023' AND row_no = 2").fetchone()[0]
    assert es.set_override("INDIRECT", relation_id=rid, mediator="Engagement (scale)", note="see Table 4",
                           store_path=str(store))
    stats = es.sync_from_db(str(main), str(store))                # classifier runs again
    assert stats["kept_manual"] == 1
    lab = es.labels_by_row(str(store))[("P5_2023", 2)]
    assert (lab["effect_type"], lab["mediator"], lab["is_manual_override"]) == ("INDIRECT", "Engagement (scale)", 1)
    assert lab["auto_effect_type"] == "UNSPECIFIED"
    # delete + re-extract the paper: new ids, one row gone -> label follows the fingerprint
    conn = sqlite3.connect(main)
    with conn:
        conn.execute("DELETE FROM relationships WHERE citekey = 'P5_2023'")
        for r in RELS:
            if r["citekey"] == "P5_2023" and r["row_no"] != 1:
                cols = list(r)
                conn.execute(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                             [r[k] for k in cols])
        new_id = conn.execute("SELECT id FROM relationships WHERE citekey = 'P5_2023' AND row_no = 2").fetchone()[0]
    conn.close()
    assert new_id != rid
    stats = es.sync_from_db(str(main), str(store), citekeys=["P5_2023"])
    assert stats["orphaned"] == 1 and stats["kept_manual"] == 1
    lab = es.labels_by_row(str(store))[("P5_2023", 2)]
    assert (lab["relation_id"], lab["effect_type"]) == (new_id, "INDIRECT")
    assert ("P5_2023", 1) not in es.labels_by_row(str(store))
    # back to automatic
    assert es.clear_override(relation_id=new_id, store_path=str(store))
    assert es.labels_by_row(str(store))[("P5_2023", 2)]["effect_type"] == "UNSPECIFIED"


# ------------------------------------------------------------------ store details
def test_edited_row_keeps_label_and_orphans_are_purged(paths):
    main, store = paths
    es.sync_from_db(str(main), str(store))
    conn = sqlite3.connect(main)
    with conn:
        conn.execute("UPDATE relationships SET quote = 'Feedback clearly impacts satisfaction.' "
                     "WHERE citekey = 'P5_2023' AND row_no = 2")
    conn.close()
    stats = es.sync_from_db(str(main), str(store))
    assert stats["orphaned"] == 0 and stats["inserted"] == 0      # matched by id + citekey + row_no
    es.sync([r for r in es.read_relationships(str(main)) if r["citekey"] != "P4_2022"], str(store))
    assert len(es.labels(str(store), include_orphaned=True)) - len(es.labels(str(store))) == 2
    from datetime import datetime, timedelta, timezone
    assert es.purge_orphans(store_path=str(store)) == 0
    assert es.purge_orphans(store_path=str(store), now=datetime.now(timezone.utc) + timedelta(days=31)) == 2


def test_duplicate_rows_get_distinct_fingerprints():
    a = rel("D", 1, "X", "Y", POS, "same quote")
    b = dict(a, row_no=2)
    fps = es.fingerprints([b, a])
    assert fps[1] == es.fingerprint(a) and fps[0] == es.fingerprint(a) + ":2"


def test_main_db_schema_unchanged_and_triads_saved(paths):
    """Completion criterion: 0 DDL change on the main database (sqlite_master + table_info)."""
    main, store = paths
    before = es.schema_signature(str(main))
    rows_before = sqlite3.connect(main).execute("SELECT COUNT(*), SUM(id) FROM relationships").fetchone()
    cells = ecd.analyze_db(str(main), str(store))
    es.set_override("TOTAL", relation_id=1, store_path=str(store))
    ecd.analyze_db(str(main), str(store))
    assert es.schema_signature(str(main)) == before
    assert sqlite3.connect(main).execute("SELECT COUNT(*), SUM(id) FROM relationships").fetchone() == rows_before
    assert cells[("Transparency", "Trust")]["status"] == "SUPPRESSION_MECHANISM"
    triads = sqlite3.connect(store).execute(
        "SELECT citekey, m_construct, mediation_pattern FROM mediation_triads ORDER BY citekey").fetchall()
    assert ("P1_2020", "Understanding", "COMPETITIVE") in triads
    assert ("P4_2022", "Perceived usefulness", "INDIRECT_ONLY") in triads
    assert sqlite3.connect(store).execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_default_store_path_next_to_main_db():
    assert es.default_store_path("C:/x/research_gap.db").replace("\\", "/").endswith("x/research_gap_effects.db")


# ------------------------------------------------------------------ summary, events, speed
def test_zero_false_conflicts_on_mediation_scenarios():
    """Completion criterion: 0 false contradictions for competitive and full mediation."""
    cells = _cells()
    summary = ecd.false_conflicts_removed(cells)
    statuses = {(x, y): c["status"] for (x, y), c in cells.items()}
    assert statuses[("Transparency", "Trust")] != "TRUE_CONTRADICTION"
    assert statuses[("Explanation", "Adoption")] != "TRUE_CONTRADICTION"
    assert statuses[("Autonomy", "Performance")] != "TRUE_CONTRADICTION"
    assert ("Transparency", "Trust", "SUPPRESSION_MECHANISM") in summary["removed"]
    assert summary["n_true_contradiction"] == 2                   # Accuracy -> Reliance, Workload -> Errors


def test_events_use_known_codes_and_params():
    for c in _cells().values():
        for code, params in ecd.effect_events(c):
            assert code in ecd.EVENT_CODES
            assert set(params) == set(ecd.EVENT_CODES[code]), code
        ctx = ecd.agent_context(c)
        assert ctx["status"] in ecd.STATUSES
        import json
        json.dumps(ctx)
        json.dumps(ecd.cell_to_json(c))


def test_500_relations_under_one_second():
    rels = []
    for p in range(50):
        ck = f"S{p:02d}_2024"
        for i in range(10):
            x, y = CONSTRUCTS[(p + i) % 8], CONSTRUCTS[8 + (p * 3 + i) % 8]
            role = "mediation" if i % 4 == 0 else "direct"
            rels.append(rel(ck, i + 1, x, y, POS if (p + i) % 3 else NEG,
                            "The indirect effect was positive." if role == "mediation" else "X affected Y.",
                            role=role, mediator="Motivation (scale)" if role == "mediation" else None))
    assert len(rels) == 500
    start = time.perf_counter()
    cells = _cells(rels)
    elapsed = time.perf_counter() - start
    assert cells and elapsed < 1.0, elapsed
