"""Tests for step 2a (no API call, the real database is never touched).

Run from the project root:
    python eval/test_step2a.py
Checks:
  1. the OpenRouter stream is decoded as UTF-8 ("β" stays "β")
  2. verify.py searches the whole paper when the AI's page is several pages off
  3. repair_mojibake() repairs "Î²" -> "β" and leaves normal text alone
  4. extract_paper_data() returns run_info, and the Gemini schema has no run_info
  5. on a COPY of research_gap.db: repair + recheck give the expected labels
"""

import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

import core.db as db  # noqa: E402
from core import extract, extract_openrouter  # noqa: E402
from core.schema import PaperExtraction, PaperInfo, TestedRelationship  # noqa: E402
from core.verify import verify_quote  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def fake_stream_response(text: str) -> requests.Response:
    """A requests.Response like OpenRouter's: SSE lines, no charset in the header."""
    chunk = {"model": "test/model:free", "choices": [{"delta": {"content": text}}]}
    body = (": OPENROUTER PROCESSING\n\n"
            f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
            "data: [DONE]\n\n").encode("utf-8")
    r = requests.Response()
    r.status_code = 200
    r.headers["Content-Type"] = "text/event-stream"
    r.raw = io.BytesIO(body)
    r.encoding = requests.utils.get_encoding_from_headers(r.headers)  # what requests sets
    return r


def test_stream_utf8():
    text = "β = 0.110, 0–3 years, “quoted”"
    r = fake_stream_response(text)
    check("1a. requests guesses ISO-8859-1 for this header (the cause of the bug)",
          (r.encoding or "").lower() == "iso-8859-1", str(r.encoding))
    served, content = extract_openrouter._read_stream(fake_stream_response(text), lambda c, p: None, time.time())
    check("1b. stream text is decoded as UTF-8", content == text, repr(content))
    check("1c. served model is read", served == "test/model:free", served)


def test_verify_far_page():
    sentence = "We do not observe that inspectors were substantially more likely to prioritize popular restaurants."
    pages = {n: f"Filler text for page {n} about other things entirely." for n in range(1, 21)}
    pages[14] = "Some text before. " + sentence + " Some text after."
    check("2a. quote 2 pages away -> PAGE_FIXED on the right page",
          verify_quote(sentence, 16, pages)[::2] == ("PAGE_FIXED", 14), str(verify_quote(sentence, 16, pages)))
    check("2b. quote on stated page -> VERIFIED", verify_quote(sentence, 14, pages)[0] == "VERIFIED")
    check("2c. quote 1 page away -> PAGE_FIXED", verify_quote(sentence, 15, pages)[::2] == ("PAGE_FIXED", 14))
    check("2d. quote that is nowhere -> UNVERIFIED",
          verify_quote("Level III violation: 1.47 (data-rich) and 1.70 (data-poor) vs 0.85", 16, pages)[0]
          == "UNVERIFIED")
    pages2 = dict(pages)
    pages2[14], pages2[15] = pages[13], pages[14]  # sentence now on p.15; stated p.13 searches 12-14 (+ 14+15 joined)
    check("2f. match in a joined pair is reported on the page that holds it",
          verify_quote(sentence, 13, pages2)[::2] == ("PAGE_FIXED", 15), str(verify_quote(sentence, 13, pages2)))
    short = "prioritize popular"  # too short to be searched over the whole paper
    check("2e. short quote is not searched over the whole paper",
          verify_quote(short + " restaurants", 5, pages)[0] == "UNVERIFIED")


def test_repair():
    broken = "β and γ".encode("utf-8").decode("latin-1")
    check("3a. 'Î²' text repaired", db.repair_mojibake(broken) == "β and γ", repr(broken))
    dash = "0–3 years".encode("utf-8").decode("latin-1")
    check("3b. dash repaired", db.repair_mojibake(dash) == "0–3 years")
    for ok_text in ["plain ASCII", "Müller", "real β already", "café", None, 12]:
        check(f"3c. unchanged: {ok_text!r}", db.repair_mojibake(ok_text) == ok_text)


def test_run_info():
    rel = TestedRelationship(hypothesis_id="H1", iv="A", iv_measure="a", dv="B", dv_measure="b",
                             relation_type="causal", functional_form="linear_positive",
                             structural_role="direct", estimator="OLS",
                             is_main_or_robustness="main", page=3, quote="q")
    fake = PaperExtraction(citekey="X_2020", tested_relationships=[rel],
                           paper_info=PaperInfo(title="t", year=2020, country_or_context="c",
                                                sample_size="s", main_method="m", base_theories=[]))
    saved = (extract.extract_with_openrouter, extract.openrouter_key, extract.input_stats,
             extract.load_dotenv)
    extract.extract_with_openrouter = lambda c, m, s: (fake, "test/model:free")
    extract.openrouter_key = lambda: "fake-key"
    extract.input_stats = lambda c: (10, 1000)
    extract.load_dotenv = lambda **k: None
    try:
        out = extract.extract_paper_data("X_2020", openrouter_models=["test/model:free"])
    finally:
        (extract.extract_with_openrouter, extract.openrouter_key, extract.input_stats,
         extract.load_dotenv) = saved
    data = json.loads(out.model_dump_json())
    ri = data.get("run_info") or {}
    check("4a. run_info saved with the extraction",
          ri.get("provider") == "OpenRouter" and ri.get("model") == "test/model:free"
          and ri.get("prompt_version") == extract.PROMPT_VERSION, str(ri))
    check("4b. relationships unchanged", data["tested_relationships"][0]["iv"] == "A")
    check("4c. Gemini schema (PaperExtraction) has no run_info",
          "run_info" not in json.dumps(PaperExtraction.model_json_schema()))


def test_db_copy():
    src = ROOT / "research_gap.db"
    if not src.exists():
        print("SKIP 5. research_gap.db not found")
        return
    tmp = Path(tempfile.mkdtemp()) / "copy.db"
    shutil.copy(src, tmp)
    db.DB_PATH = str(tmp)  # every db function now works on the copy
    try:
        def rows():
            c = sqlite3.connect(tmp)
            out = {(k, n): (s, vp, q) for k, n, s, vp, q in c.execute(
                "SELECT citekey, row_no, verify_status, verified_page, quote FROM relationships")}
            c.close()
            return out
        before = rows()
        fixed = db.repair_broken_characters()
        db.recheck_quotes()
        after = rows()
        broken = [k for k, v in after.items() if any(m in (v[2] or "") for m in ("Î", "â\x80", "Ã"))]
        check("5a. no broken characters left in quotes", not broken, str(broken))
        print(f"     repaired rows per paper: {fixed}")
        lost = [k for k in before if before[k][0] == "VERIFIED" and after[k][0] != "VERIFIED"]
        check("5b. no VERIFIED row lost its label", not lost, str(lost))
        kim7 = after.get(("Kim_2023", 7))
        if kim7:
            check("5c. Kim_2023 #7 -> PAGE_FIXED on p.14", kim7[:2] == ("PAGE_FIXED", 14), str(kim7[:2]))
        print("     label changes:")
        for k in sorted(before):
            if before[k][:2] != after[k][:2]:
                print(f"       {k[0]} #{k[1]}: {before[k][0]} -> {after[k][0]} (p.{after[k][1]})")
        c = sqlite3.connect(tmp)
        bad_json = [k for k, j in c.execute(
            "SELECT citekey, extraction_json FROM papers WHERE extraction_json IS NOT NULL")
            if "Î²" in j or "â\x80" in j]
        c.close()
        check("5d. extraction_json repaired too", not bad_json, str(bad_json))
        n_again = db.repair_broken_characters()
        check("5e. running repair again changes nothing", n_again == {}, str(n_again))
    finally:
        db.DB_PATH = "research_gap.db"


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_stream_utf8()
    test_verify_far_page()
    test_repair()
    test_run_info()
    test_db_copy()
    print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1 if FAILED else 0)
