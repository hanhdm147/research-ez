"""Tests for eval/run_eval.py with made-up data whose right answer is known.

Run from the project root:
    python eval/test_run_eval.py
No API call; the database is not used (the pages are made up too).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import run_eval as ev  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def g(gid, iv, dv, form, role="direct", moderator=None, priority="core", page=5, **kw):
    return {"gold_id": gid, "priority": priority, "iv": iv, "iv_aliases": kw.get("iv_aliases", []),
            "dv": dv, "dv_aliases": kw.get("dv_aliases", []), "moderator": moderator,
            "moderator_aliases": kw.get("moderator_aliases", []), "mediator": None,
            "structural_role": role, "functional_form": form, "page": page, "quote": "x"}


def p(iv, dv, form, role="direct", moderator=None, page=5, quote=""):
    return {"iv": iv, "dv": dv, "moderator": moderator, "mediator": None, "structural_role": role,
            "functional_form": form, "page": page, "quote": quote}


# Pages: every model quote below is on page 5, except the "not found" one.
PAGES = {5: "Results. Treatment reduces the refund rate. Treatment reduces picking time. "
            "The effect is larger for experienced workers. Experience lowers usage. "
            "Treatment raises work volume. Training improves morale of the staff members.",
         6: "Other text on page six about something else entirely."}

GOLD = {"status": "reviewed", "relationships": [
    g("G1", "Wayfinding technology", "Batch refund rate", "linear_negative", iv_aliases=["Treatment"],
      dv_aliases=["Refund rate"]),
    g("G2", "Wayfinding technology", "Batch picking time", "linear_negative", iv_aliases=["Treatment"]),
    g("G3", "Wayfinding technology", "Batch refund rate", "linear_negative", role="moderation",
      moderator="Experience", iv_aliases=["Treatment"]),
    g("G4", "Experience", "Technology usage", "linear_negative"),
    g("G5", "Wayfinding technology", "Work volume", "linear_positive", iv_aliases=["Treatment"]),
    g("O1", "Wayfinding technology", "Batch refund rate", "linear_negative", role="moderation",
      moderator="Experience x Lower skilled", priority="optional", iv_aliases=["Treatment"]),
]}

PRED = {"run_info": {"model": "test/model:free", "prompt_version": "v9"}, "rels": [
    p("Treatment", "Refund rate", "linear_negative", quote="Treatment reduces the refund rate."),          # G1 ok
    p("Wayfinding technology access", "Batch picking time", "linear_negative",
      quote="Treatment reduces picking time."),                                                          # G2 ok
    p("Treatment", "Batch refund rate", "linear_positive", role="moderation",
      moderator="Experience (batches before the experiment)",
      quote="The effect is larger for experienced workers."),                                            # G3 wrong sign
    p("Experience", "Technology usage", "linear_negative", quote="Experience lowers usage."),             # G4 ok
    p("Work volume", "Wayfinding technology", "linear_positive", quote="Treatment raises work volume."),  # G5 swapped
    p("Training", "Staff morale", "linear_positive", quote="Training improves morale of the staff members."),  # extra
    p("Treatment", "Batch refund rate", "linear_negative", role="moderation",
      moderator="Experience × Lower skilled", page=6,
      quote="H1: Treatment will positively influence refund rates of experienced shoppers."),           # O1, hyp, not found
]}


def test_names():
    check("1a. brackets and case ignored", ev.norm_name("Experience (number of batches)") == "experience")
    check("1b. alias match is 100", ev.name_sim("Refund rate", "Batch refund rate", ["Refund rate"]) == 100)
    sub = ev.name_sim("Interquartile difference of batch refund rate", "Batch refund rate", [])
    check("1c. longer different variable does not reach 100", sub < 100, str(sub))
    check("1d. two-way moderator never matches three-way",
          ev.moderator_sim("Experience", "Experience x Lower skilled", []) == 0)
    check("1e. '×' and 'x' are the same", ev.moderator_sim("Experience × Lower skilled (..)",
                                                             "Experience x Lower skilled", []) == 100)
    check("1f. moderator parts in another order still match",
          ev.moderator_sim("Lower skilled x Experience", "Experience x Lower skilled", []) == 100)


def test_paper():
    s, detail = ev.evaluate_paper("Fake_2020", "test", PRED, GOLD, PAGES)
    res = {d["gold_id"]: d["result"] for d in detail if d["gold_id"] != "-"}
    check("2a. G1, G2, G4 found", all(res[k] == "found" for k in ("G1", "G2", "G4")), str(res))
    check("2b. G3 found with wrong sign", res["G3"] == "found_wrong_sign", res["G3"])
    check("2c. G5 reported as swapped iv/dv", res["G5"] == "swapped_iv_dv", res["G5"])
    check("2d. optional O1 found", res["O1"] == "found", res["O1"])
    extras = [d["pred_rel"] for d in detail if d["result"] == "extra"]
    check("2e. one extra row (Training -> Staff morale)", extras == ["Training -> Staff morale"], str(extras))
    check("2f. recall_core = 4/5", s["matched_core"] == 4 and s["gold_core"] == 5 and abs(s["recall_core"] - 0.8) < 1e-9,
          f"{s['matched_core']}/{s['gold_core']}")
    check("2g. precision = 5/7 (4 core + 1 optional of 7 rows)", abs(s["precision"] - 5 / 7) < 1e-9, str(s["precision"]))
    check("2h. sign_acc = 4/5 (G3 wrong)", abs(s["sign_acc"] - 4 / 5) < 1e-9, str(s["sign_acc"]))
    check("2i. counts: extra 1, swapped 1, missed core 1",
          (s["extra"], s["swapped"], s["missed_core"]) == (1, 1, 1), str((s["extra"], s["swapped"], s["missed_core"])))
    check("2j. quotes: 6 VERIFIED, 1 UNVERIFIED", (s["verified"], s["unverified"]) == (6, 1),
          str((s["verified"], s["page_fixed"], s["unverified"])))
    check("2k. one hypothesis quote", s["hyp_quotes"] == 1, str(s["hyp_quotes"]))
    check("2l. run_info shown", (s["model"], s["prompt"]) == ("test/model:free", "v9"))
    check("2m. found core ids listed", s["found_core_ids"] == "G1 G2 G3 G4", s["found_core_ids"])


def test_reasons():
    pages = {3: "Intro text. " * 20, 4: "We find that the effect is large and significant for all firms in the "
             "sample. Journal of Things 12 © 2026",
             5: "Journal of Things 13 © 2026 with a positive sign across models and years."}
    check("3a. '...' -> stitched", ev.unverified_reason("A happened... then B", 4, pages, 50) == "stitched")
    check("3b. mostly numbers -> table_numbers",
          ev.unverified_reason("Level III: 1.47 (0.2) vs 0.85, p = .02", 4, pages, 40) == "table_numbers")
    q = "the effect is large and significant for all firms in the sample with a positive sign across models and years"
    check("3c. split by a running header -> page_break", ev.unverified_reason(q, 4, pages, 80) == "page_break",
          ev.unverified_reason(q, 4, pages, 80))
    pages2 = {4: "Body text here. Specifically, an increase of ten batches performed by a Journal 18 © 2026",
              5: "Journal 19 © 2026 worker in a particular store is associated with a relative increase in volume."}
    q2 = "Specifically, an increase of ten batches performed by a worker in a particular store is associated with a relative increase in volume"
    check("3e. page change far from the middle -> page_break",
          ev.unverified_reason(q2, 4, pages2, 80) == "page_break", ev.unverified_reason(q2, 4, pages2, 80))
    check("3d. low score -> not_found", ev.unverified_reason("Totally different words here now", 4, pages, 30)
          == "not_found")


def test_stability():
    rows = ev.stability([
        {"label": "A", "citekey": "X", "gold_core": 3, "found_core_ids": "G1 G2"},
        {"label": "B", "citekey": "X", "gold_core": 3, "found_core_ids": "G2 G3"}])
    check("4a. overlap = 1/3", rows and rows[0][5] == "33%", str(rows))
    check("4b. only-A / only-B ids", rows and rows[0][6] == "G1" and rows[0][7] == "G3", str(rows))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_names()
    test_paper()
    test_reasons()
    test_stability()
    print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1 if FAILED else 0)
