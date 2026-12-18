# Contributing to Research EZ

Thank you for helping. Bug reports, small fixes and new ideas are welcome.

## Set up (Windows)

Follow [Manual setup](README.md#manual-setup) in the README. Then run the repository rule checks:

```powershell
python -m pytest tests/test_repo_guards.py -q
```

Before a pull request that changes code, also run `python -m pytest tests eval -q`. The full suite takes several minutes and does not call real APIs.

## Project rules

[AGENTS.md](AGENTS.md) is the rule file for people and coding agents. The main points:

- Everything in the repository is written in English.
- Every interface text exists in Vietnamese, English and Traditional Chinese.
- `core/` emits event codes and numbers; the interface translates them.
- Never commit `.env`, databases, PDFs, `exports/` or the SCImago file.

## Good first issues

1. Bundle PDF.js locally so that a PDF opens without internet ([reader.js](components/pdf_annotator/frontend/reader.js)).
2. Keep the selected values of the Field search controls when the interface language changes.
3. Build a clearer BibTeX citation key when the first author is missing.
4. Add a reviewed extraction answer key in [eval/gold](eval/gold/), or finish the draft one.
5. Write the first test questions from the [answer key template](eval/questions/answer_key_template.json).
