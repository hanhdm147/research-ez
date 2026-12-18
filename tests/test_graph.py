"""Tests for step 5 (knowledge graph + gap map). No AI; made-up data with known answers.

Run from the project root:
    python tests/test_graph.py
Made-up data (all approved):
  P1 2020  Technology -> picking time (negative; picking time = Service Efficiency, polarity -1)
  P1 2020  Technology -> refund rate (not significant; refund rate = Service Quality, polarity -1)
  P2 2023  Technology -> picking time (positive)  -> with P1: mixed after the flip
  P2 2023  Technology -> picking time moderated by Experience (interaction; not counted in X -> Y)
  P2 2023  Training -> Service Quality (positive, robustness, IV/DV polarity +1)
  P3 2024  Unknown var -> Service Quality (IV not confirmed -> skipped)
Expected: Technology -> Service Efficiency: 2 tests (+1 from the flip, -1) = mixed, moderator
Experience; Technology -> Service Quality: 1 test, ns; Training -> Service Quality: 1 test, positive.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import core.db as db  # noqa: E402
from core import gap_map as gm  # noqa: E402
from core import graph as gr  # noqa: E402
from core.normalize import var_key  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def rel(citekey, row, iv, ivm, dv, dvm, form, role="direct", moderator=None, main="main"):
    return {"citekey": citekey, "row_no": row, "iv": iv, "iv_measure": ivm, "dv": dv, "dv_measure": dvm,
            "functional_form": form, "structural_role": role, "moderator": moderator, "mediator": None,
            "estimator": "OLS" if citekey != "P2_2023" else "2SLS", "is_main_or_robustness": main,
            "relation_type": "causal", "page": 3, "quote": f"quote {citekey} {row}", "verify_status": "VERIFIED",
            "approved": 1, "hypothesis_id": "NA"}


RELS = [
    rel("P1_2020", 1, "Wayfinding access", "1 = treatment", "Picking time", "seconds", "linear_negative"),
    rel("P1_2020", 2, "Wayfinding access", "1 = treatment", "Refund rate", "% refunded", "not_significant"),
    rel("P2_2023", 1, "Wayfinding access", "1 = treatment", "Picking time", "seconds", "linear_positive"),
    rel("P2_2023", 2, "Wayfinding access", "1 = treatment", "Picking time", "seconds", "linear_negative",
        role="moderation", moderator="Experience (batches before)"),
    rel("P2_2023", 3, "Training", "hours", "Service quality", "survey", "linear_positive", main="robustness"),
    rel("P3_2024", 1, "Unknown var", "", "Service quality", "survey", "linear_positive"),
]


def var(name, measure, construct, polarity=1, status="confirmed"):
    return {"var_key": var_key(name, measure), "raw_name": name, "measure": measure, "construct": construct,
            "polarity": polarity, "status": status}


VARS = [var("Wayfinding access", "1 = treatment", "Technology"),
        var("Picking time", "seconds", "Service Efficiency", -1),
        var("Refund rate", "% refunded", "Service Quality", -1),
        var("Training", "hours", "Training"),
        var("Service quality", "survey", "Service Quality"),
        var("Experience", "batches before", "Worker Experience"),
        var("Unknown var", "", "Something", status="suggested")]
VMAP = {v["var_key"]: v for v in VARS}
YEARS = {"P1_2020": 2020, "P2_2023": 2023, "P3_2024": 2024}


def test_build():
    # strict mode (classic ui/classic_tools.py map): rows with unconfirmed variables are skipped and counted
    tests, skipped = gr.build_tests(RELS, VMAP, YEARS, include_provisional=False)
    # FB-11 default: the same row enters as a provisional test (suggested construct or raw name)
    prov, none_left = gr.build_tests(RELS, VMAP, YEARS)
    check("1p. provisional: 6 tests, 0 skipped, one marked provisional on the IV",
          len(prov) == 6 and not none_left and [t["provisional"] for t in prov if t["provisional"]] == [["iv"]])
    check("1a. 5 tests, 1 skipped (IV only suggested, not confirmed)",
          len(tests) == 5 and len(skipped) == 1 and skipped[0]["reason"] == "iv", f"{len(tests)} {skipped}")
    t1 = tests[0]
    check("1b. negative on picking time -> positive on Service Efficiency (flipped)",
          (t1["x"], t1["y"], t1["sign"], t1["flipped"]) == ("Technology", "Service Efficiency", "+", True), str(t1))
    check("1c. not significant stays 0, never flipped", tests[1]["sign"] == "0" and not tests[1]["flipped"])
    check("1d. moderator mapped to its construct", tests[3]["moderators"] == ["Worker Experience"])
    check("1e. year attached", tests[2]["year"] == 2023)
    g = gr.build_graph(tests)
    e = g.edges["Technology", "Service Efficiency"]
    check("1f. edge counts: 2 counted tests (+1, -1); moderation row not counted",
          (e["n"], e["pos"], e["neg"], len(e["tests"])) == (2, 1, 1, 3), str({k: e[k] for k in ("n", "pos", "neg")}))
    check("1g. moderators kept on the edge", e["moderators"] == {"Worker Experience"})
    check("1h. papers of the edge", e["papers"] == {"P1_2020", "P2_2023"})
    js = gr.graph_to_json(g)
    check("1i. JSON export has nodes and edges with lists (no sets)",
          len(js["nodes"]) == 4 and all(isinstance(ed["papers"], list) for ed in js["edges"]))


def test_map():
    tests, _ = gr.build_tests(RELS, VMAP, YEARS, include_provisional=False)
    cells, rows, cols = gm.build_cells(tests)
    check("2a. Technology -> Service Efficiency is mixed (⚡)", cells[("Technology", "Service Efficiency")]["status"] == "mixed")
    check("2b. Technology -> Service Quality is ns", cells[("Technology", "Service Quality")]["status"] == "ns")
    check("2c. Training -> Service Quality positive", cells[("Training", "Service Quality")]["status"] == "positive")
    check("2d. rows / columns, most tested first", rows == ["Technology", "Training"]
          and cols == ["Service Efficiency", "Service Quality"], f"{rows} {cols}")
    check("2e. gap: Training -> Service Efficiency", gm.gap_cells(cells, rows, cols) == [("Training", "Service Efficiency")])
    for args, expected in (((1, 0, 0, 0), "positive"), ((0, 2, 0, 0), "negative"), ((1, 1, 0, 0), "mixed"),
                           ((0, 1, 1, 0), "mixed"), ((0, 0, 3, 0), "ns"), ((0, 0, 0, 1), "nonlinear"),
                           ((0, 0, 0, 0), "empty")):
        check(f"2f. cell_status{args} = {expected}", gm.cell_status(*args) == expected)
    only_main = gm.filter_tests(tests, main_only=True)
    check("2g. main-only filter drops the robustness test",
          ("Training", "Service Quality") not in gm.build_cells(only_main)[0])
    by_year = gm.filter_tests(tests, years=(2021, 2024))
    c2 = gm.build_cells(by_year)[0][("Technology", "Service Efficiency")]
    check("2h. year filter 2021-2024: only P2 (positive on picking time) -> negative on Service Efficiency",
          (c2["n"], c2["status"]) == (1, "negative"), str((c2["n"], c2["status"])))
    check("2i. estimator filter", len(gm.filter_tests(tests, estimators=["2SLS"])) == 3)

    labels = {s: s for s in gm.STATUS_ORDER}
    labels.update(x="Y", y="X", hover_tests="{n} {pos} {neg} {ns} {nl}", hover_papers="{p}", hover_mods="{m}",
                  hover_empty="gap")
    fig = gm.make_figure(cells, rows, cols, labels)
    names = [t.name for t in fig.data]
    check("2j. one trace per status present (positive, mixed, ns, empty)",
          names == ["positive", "mixed", "ns", "empty"], str(names))
    mixed = next(t for t in fig.data if t.name == "mixed")
    check("2k. cell text = symbol + count (⚡2), never colour alone", list(mixed.text) == ["⚡2"])
    check("2l. axes keep the row / column order", list(fig.layout.xaxis.categoryarray) == cols
          and list(fig.layout.yaxis.categoryarray) == list(reversed(rows)))
    check("2m. drawn as scatter squares (selectable points)", all(t.type == "scatter" and t.marker.symbol == "square"
                                                                  for t in fig.data))
    net = gm.network_figure(gr.build_graph(tests), {"node_hover": "{n} {d}"})
    check("2n. network: 4 nodes, 3 arrows", len(net.data[0].x) == 4 and len(net.layout.annotations) == 3)


def add_data():
    conn = db.get_connection()
    for key, year in YEARS.items():
        conn.execute("INSERT INTO papers (citekey, pdf_filename, year) VALUES (?, ?, ?)", (key, key + ".pdf", year))
    for r in RELS:
        cols = list(r)
        conn.execute(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     [r[c] for c in cols])
    conn.commit()
    conn.close()
    db.save_variables([dict(v, source="user") for v in VARS])


def test_app():
    from streamlit.testing.v1 import AppTest
    db.DB_PATH = str(Path(tempfile.mkdtemp()) / "app.db")
    db.init_db()
    at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
    check("3a. no data -> clear message", any("Chưa có kiểm định nào" in i.value for i in at.info) and not at.exception,
          str([e.value for e in at.exception]))
    add_data()
    at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
    summ = [m.value for m in at.markdown if "kiểm định ·" in m.value]
    check("3b. summary: 4 counted tests, 3 pairs, 4 constructs, 1 gap, 1 skipped",
          summ and summ[0].startswith("**4** kiểm định · **3** cặp") and "**4** khái niệm" in summ[0]
          and "1 ô trống" in summ[0] and "1 quan hệ" in summ[0], str(summ))
    sel = next(s for s in at.selectbox if s.key and s.key.startswith("gm_pick_"))
    sel.select("Technology → Service Efficiency").run()
    counts = [m.value for m in at.markdown if "kiểm định (dương" in m.value]
    check("3c. pair details: 2 tests (1 positive, 1 negative) from 2 papers",
          counts and "2 kiểm định (dương 1, âm 1" in counts[0] and "từ 2 paper" in counts[0], str(counts))
    check("3d. moderators listed", any("Worker Experience" in m.value for m in at.markdown))
    sel = next(s for s in at.selectbox if s.key and s.key.startswith("gm_pick_"))
    sel.select("Training → Service Efficiency").run()
    check("3e. empty pair -> 'possible gap' message", any("chưa có kiểm định nào" in i.value for i in at.info))
    at.checkbox(key="gm_main").check().run()
    check("3f. main-only filter shows the filtered count", any("Sau khi lọc: 3 kiểm định" in c.value for c in at.caption),
          str([c.value for c in at.caption][:6]))
    at.radio[0].set_value(list(at.radio[0].options)[1]).run()
    check("3g. English: no error, summary translated", not at.exception
          and any("tests ·" in m.value for m in at.markdown), str([e.value for e in at.exception]))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_build()
    test_map()
    test_app()
    print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1 if FAILED else 0)
