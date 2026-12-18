# Reference data

## thesis_table_2_1.csv

Not distributed: the file is unpublished thesis material and stays on the author's computer.
`eval/compare_table_2_1.py` needs a local copy.

Hân's own coding of the library papers: Table 2.1 "The review of selected studies on AI applications in
tourism" of her thesis (copied 2026-12-03 with her consent; the thesis itself is not in the repository).
One row per paper, 19 rows, columns: `citekey` (added, the app's paper ID), `thesis_study` (as cited in
the thesis), `theme`, `research_background`, `sample_and_methods`, `theory`, `antecedents`, `mediators`,
`moderators`, `consequences`, `key_findings`. Lists inside a cell are separated by "; ".

Notes:
- The thesis row "This study" is left out (it is Hân's own study, not a library paper).
- `Hu_2025` is in the library but not in the table.
- Seyfi et al. 2025a / 2025b / 2025c = `Seyfi_2025` / `Seyfi_2025_3` / `Seyfi_2025_2` (matched by title).
- Four papers carry another year in the thesis than in their citekey (online-first vs. issue year):
  Topsakal (2025) = `Topsakal_2024`, Arora et al. (2025) = `Arora_2024`, Li et al. (2025) = `Li_2024`,
  Duong et al. (2025) = `Duong_2024`.
- Text copied as printed, including two spelling slips of the thesis ("undergradute", "agaist"); "Fisrt"
  was corrected to "First".

Use: reference for construct / theory / method recall of the extraction (A7, FB-10), expected TCCM counts
(A4, FB-21) and the answer key of the evaluation (FB-16). It has no hypothesis labels, signs or PDF pages,
so it does not replace the relationship-level keys in `eval/gold/` (see FB-30 in
`docs/feedback_backlog.md`).
