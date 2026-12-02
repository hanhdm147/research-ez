# The 10 test questions (proposal evaluation)

This folder holds the answer key for the evaluation promised in the proposal (slide 10):
on 10 test questions, **≥ 80% top-3 gap accuracy**, **≥ 90% citation accuracy** and
**100% complete Gap Card fields**, compared with a **Vector RAG baseline**.

| File | Who writes it | What it is |
|---|---|---|
| `answer_key_template.json` | (given) | Empty form with 10 questions. Copy it to `answer_key.json`. |
| `answer_key.json` | Hân, by hand, **before any run** | The expected gaps for each question. |
| `../question_runs/<label>.json` | a system (graph agent, `eval/baseline_rag.py`) | What the system answered. |
| `../question_runs/<label>_judgments.json` | Hân, by hand (optional) | Overrides the automatic matching for some questions. |

Scoring: `python eval/score_questions.py <label> [<label> ...] [--detail]`.
Checking the answer key only: `python eval/score_questions.py --check`.

## 1. Answer key (`answer_key.json`)

Rules from the proposal: answers use **gaps that the authors state in their own papers**, and
they are **written before the system is run** (put the date in `written_before_run`).

```json
{
  "version": 1,
  "status": "final",
  "written_before_run": "2026-12-05",
  "author": "Han",
  "library": ["Knight_2026", "Liu_2026", "Wang_2023"],
  "questions": [
    {
      "qid": "Q01",
      "question": "What is still unknown about how trust in algorithms affects their use by gig workers?",
      "scope": "multi_paper",
      "notes": "free text, not scored",
      "expected_gaps": [
        {
          "gap_id": "Q01-G1",
          "gap_type": 3,
          "description": "Evidence comes from one platform in one country; other gig contexts are untested.",
          "x": "Trust in algorithms", "x_aliases": ["algorithmic trust"],
          "y": "Algorithm usage", "y_aliases": ["adherence", "reliance"],
          "keywords": ["gig", "context"],
          "min_keywords": 1,
          "source": {"citekey": "Liu_2026", "page": 31, "quote": "Future research could examine ..."}
        }
      ]
    }
  ]
}
```

*(The example above is made up to show the format. It is not an answer.)*

Fields of a question:
- `qid`: `Q01` … `Q10`, unique.
- `question`: the question exactly as it will be typed into the chat.
- `scope`: `single_paper` (one paper is enough to answer) or `multi_paper` (the answer links
  several papers). The score is also reported per scope, because the proposal expects the
  graph to beat the baseline on multi-paper questions.
- `expected_gaps`: one or more acceptable gaps. A question is a **hit** if **any** of them is
  found in the first 3 Gap Cards.

Fields of an expected gap:
- `gap_id`: unique over the whole file, e.g. `Q01-G1`.
- `gap_type`: 1–8 from Guidebook 8.1, or `null` to accept any type.
- `description`: the gap in one or two sentences (for people; not used for matching).
- `x`, `y` (+ `x_aliases`, `y_aliases`): the two constructs. Both must appear in the card text.
- `keywords` (+ `min_keywords`, default: all): words or short phrases that must appear in the
  card text.
- `source`: where the authors state the gap (citekey, PDF page, quote). Required, so that each
  answer can be checked later.

Give `x`/`y`, `keywords`, or both. A gap with neither cannot be matched automatically; the
question is then reported as "needs judgment" and counts as a miss until a judgments file
decides it.

### How a card is matched to an expected gap (automatic, no AI)

"Card text" = title + description + research question. A card matches an expected gap when all
the criteria the gap gives are met:
1. `gap_type`: equal, if both the card and the gap have one;
2. `x` and `y`: each name (or an alias) appears in the card text (fuzzy, ≥ 85/100, punctuation
   and case ignored);
3. `keywords`: at least `min_keywords` of them appear in the card text (same fuzzy rule).

Tip: choose short, specific keywords and add the synonyms the papers use as aliases. If the
automatic rule is wrong for a question, write a judgment (section 3) instead of loosening the rule.

## 2. Run file (`eval/question_runs/<label>.json`)

This is the contract between the systems and the scorer. Step 6b (graph agent) should save its
answers in this format; `eval/baseline_rag.py` already does.

```json
{
  "label": "graph_v1",
  "system": "graph",
  "created_at": "2026-12-10 21:00:00",
  "run_info": {"model": "...", "prompt_version": "..."},
  "answers": [
    {
      "qid": "Q01",
      "latency_s": 12.4,
      "tokens_in": 5400,
      "tokens_out": 900,
      "gap_cards": [
        {
          "title": "...",
          "gap_type": 3,
          "description": "...",
          "research_question": "...",
          "citations": [{"citekey": "Liu_2026", "page": 12, "quote": "..."}],
          "novelty_label": "...",
          "related_papers": []
        }
      ]
    }
  ]
}
```

- `gap_cards` are ranked, best first; only the first 3 are scored.
- `latency_s`, `tokens_in`, `tokens_out` may be `null` (they are only averaged).
- A question missing from `answers` counts as a miss.

### Gap Card completeness

The required fields come from Guidebook 8.2 (`REQUIRED_FIELDS` in `eval/score_questions.py`):
`title`, `description`, `research_question`, `novelty_label` (non-empty text), `gap_type`
(1–8), `citations` (at least one, each with `citekey`, `page` and `quote`) and `related_papers`
(a list, which may be empty when the critic finds nothing).

### Citation accuracy

Each citation in the first 3 cards is checked against the page text in `research_gap.db`
with `core/verify.py` (the same check as in the Review tab):

| Result | Meaning |
|---|---|
| `OK` | the paper is in the library and the quote is on the stated PDF page |
| `WRONG_PAGE` | the quote exists, but on another page |
| `WRONG_PAPER` | the citekey is not in the library |
| `NOT_FOUND` | the quote is not in the paper |
| `INCOMPLETE` | citekey, page or quote is missing |

Citation accuracy = `OK` / all citations.

## 3. Judgments (`eval/question_runs/<label>_judgments.json`, optional)

For the questions listed here, the automatic matching is replaced by your decision:

```json
{
  "Q04": {"matches": {"Q04-G1": 2}, "note": "card 2 says the same gap in other words"},
  "Q07": {"matches": {}, "note": "no card is about the expected gap"}
}
```

`matches` maps a `gap_id` to the rank (1–3) of the card that finds it; `{}` means "no hit".
Write judgments without looking at the other system's results, and keep the notes, so that
the comparison stays fair.
