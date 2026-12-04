"""UI text of redesign batch 3 (steps 7-9: FB-54, FB-56, FB-60, FB-61, pre-check), in the 3 languages.

Merged into V2_TEXT by ui/v2/i18n.py and into the classic APP.py texts (same keys in every language,
same str.format params).
"""

from __future__ import annotations

VI, EN, ZH = "🇻🇳 Tiếng Việt", "🇬🇧 English", "🇹🇼 繁體中文"

B3_TEXT = {VI: {}, EN: {}, ZH: {}}


def add(key: str, vi: str, en: str, zh: str) -> None:
    B3_TEXT[VI][key], B3_TEXT[EN][key], B3_TEXT[ZH][key] = vi, en, zh


# ---------------------------------------------------------------- step 7 (FB-54): four linear screens
add("nav_library", "1. Bài báo", "1. Papers", "1. 論文")
add("nav_fix", "2. Kiểm tra & hài hòa", "2. Audit & Harmonize", "2. 稽核與統整")
add("nav_evidence", "3. Bảng tổng quan & gap", "3. Lit Review Table & Gaps", "3. 文獻總表與缺口")
add("nav_model", "4. Model Studio", "4. Model Studio", "4. 模型工作室")
add("next_step_hint", "Bạn có thể sang bước sau bất cứ lúc nào; không có bước nào bị khóa.",
    "You can move on at any time; no step is locked.", "您隨時可以前往下一步；沒有任何步驟被鎖定。")
add("next_step_btn", "Bước tiếp theo → {step}", "Next step → {step}", "下一步 → {step}")
add("lib_view_more", "⋯ Thêm", "⋯ More", "⋯ 更多")
add("lib_more_find", "Tìm bài báo (OpenAlex)", "Find papers (OpenAlex)", "尋找論文（OpenAlex）")
add("set_scope_moved", "Phạm vi tổng quan (chủ đề, biến phụ thuộc chính) nay nằm ở màn hình 1. Bài báo.",
    "The review scope (topic, focal DV) is now on screen 1. Papers.",
    "文獻回顧範圍（主題、主要依變數）現在位於第 1 個畫面「論文」。")
add("help_page_library",
    "**1. Bài báo**: bước đầu của 4 bước.\n\n- **Phạm vi**: chủ đề tổng quan và biến phụ thuộc chính (dùng cho tìm kiếm OpenAlex và câu hỏi gap).\n- **Danh sách**: tiến độ từng bài; bài chưa phân tích có kết quả **kiểm tra nhanh thiết kế** ✓ / ⚠ / ✗ từ trang 1 (không dùng AI).\n- **Nhập PDF**, **Phân tích AI** (kiểm tra nhanh hiện trước, bạn có thể sửa bằng một cú nhấp; không chặn gì).\n- **⋯ Thêm**: tìm bài báo bằng OpenAlex.\n- Thanh bước ở trên và nút **Bước tiếp theo** ở dưới: đi tới bất kỳ bước nào.",
    "**1. Papers**: the first of four steps.\n\n- **Scope**: review topic and focal outcome (used by the OpenAlex search and the gap questions).\n- **List**: progress of every paper; papers not analyzed yet show the **design pre-check** ✓ / ⚠ / ✗ read from page 1 (no AI).\n- **Import PDF**, **AI analysis** (the pre-check comes first, change it with one click; nothing is blocked).\n- **⋯ More**: find papers with OpenAlex.\n- The stepper on top and the **Next step** button at the bottom: go to any step.",
    "**1. 論文**：四個步驟中的第一步。\n\n- **範圍**：回顧主題與主要結果變數（用於 OpenAlex 搜尋與缺口問題）。\n- **清單**：每篇論文的進度；尚未分析的論文顯示從第 1 頁讀出的**設計快速檢查** ✓ / ⚠ / ✗（不用 AI）。\n- **匯入 PDF**、**AI 分析**（先顯示快速檢查，一鍵即可修改；不會阻擋任何事）。\n- **⋯ 更多**：用 OpenAlex 尋找論文。\n- 上方的步驟列與下方的**下一步**按鈕：可前往任何步驟。")

# ---------------------------------------------------------------- step 9b: page-1 design pre-check
add("pc_good", "Phù hợp", "Fits", "適合")
add("pc_partial", "Một phần", "Partly", "部分")
add("pc_none", "Không phù hợp", "No fit", "不適合")
add("pc_unknown", "Chưa rõ", "Unclear", "不明")
add("pc_change", "Bạn đánh giá", "Your call", "您的判斷")
add("pc_detail", "Kiểm tra nhanh thiết kế (trang 1)", "Design pre-check (page 1)", "設計快速檢查（第 1 頁）")
add("pc_title", "🩺 Kiểm tra nhanh thiết kế: {n} bài chờ phân tích · ✓ {good} · ⚠ {partial} · ✗ {none} · ? {unknown}",
    "🩺 Design pre-check: {n} papers waiting · ✓ {good} · ⚠ {partial} · ✗ {none} · ? {unknown}",
    "🩺 設計快速檢查：{n} 篇待分析 · ✓ {good} · ⚠ {partial} · ✗ {none} · ? {unknown}")
add("pc_intro",
    "Đọc tiêu đề, tóm tắt và từ khóa ở 1–2 trang đầu (không dùng AI, không tốn lượt gọi). ✓ = có kiểm định giả thuyết định lượng; ⚠ = chỉ một phần (fsQCA, meta-analysis, dữ liệu thứ cấp, phương pháp hỗn hợp); ✗ = không có kiểm định thống kê. Không chặn gì: bạn vẫn phân tích được mọi bài; thay đổi của bạn được ghi lại.",
    "Reads the title, abstract and keywords on the first 1–2 pages (no AI, no API call). ✓ = quantitative hypothesis tests; ⚠ = only in part (fsQCA, meta-analysis, secondary data, mixed methods); ✗ = no statistical tests. Nothing is blocked: you can still analyze every paper; your changes are logged.",
    "讀取前 1–2 頁的標題、摘要與關鍵字（不用 AI、不呼叫 API）。✓ = 定量假設檢定；⚠ = 僅部分適用（fsQCA、統合分析、次級資料、混合方法）；✗ = 沒有統計檢定。不會阻擋任何事：您仍可分析每篇論文；您的變更會被記錄。")
add("pc_cues", "Dấu hiệu: {cues}", "Cues: {cues}", "線索：{cues}")
add("pc_no_cue", "không thấy từ nào về thiết kế", "no design word found", "未發現設計相關字詞")
add("pc_why_partial", "AI sẽ chỉ lấy được một phần các dòng", "the AI will find rows for part of it only",
    "AI 只能擷取部分資料列")
add("pc_why_none", "có thể không có dòng X → Y nào", "probably no X → Y row at all", "可能沒有任何 X → Y 資料列")
add("pc_why_unknown", "hãy xem trang 1 trước khi phân tích", "look at page 1 before the analysis",
    "分析前請先看第 1 頁")

# ---------------------------------------------------------------- step 8: shared filter, map -> gaps, chips
add("flt_design", "Thiết kế", "Design", "研究設計")
add("flt_theme", "Chủ đề (theme)", "Theme", "主題")
add("flt_country", "Quốc gia", "Country", "國家")
add("flt_years", "Năm", "Years", "年份")
add("flt_all", "Tất cả", "All", "全部")
add("flt_none", "(trống)", "(none)", "（無）")
add("flt_reset", "Bỏ lọc", "Clear the filter", "清除篩選")
add("flt_line_all", "Bộ lọc chung cho bảng nghiên cứu, bản đồ và bảng TCCM: đang hiện cả {n} bài.",
    "One filter for the study table, the map and the TCCM table: showing all {n} papers.",
    "研究總表、地圖與 TCCM 表共用同一篩選：目前顯示全部 {n} 篇論文。")
add("flt_line", "Bộ lọc chung: {k} / {n} bài (cùng áp dụng cho bảng nghiên cứu, bản đồ và bảng TCCM).",
    "Shared filter: {k} of {n} papers (the study table, the map and the TCCM table show the same papers).",
    "共用篩選：{n} 篇中的 {k} 篇（研究總表、地圖與 TCCM 表顯示相同論文）。")
add("flt_gaps_note", "Khoảng trống luôn được tìm trên toàn bộ thư viện (bộ lọc không áp dụng ở đây).",
    "Gaps are always found over the whole library (the filter does not apply here).",
    "缺口一律以整個文獻庫尋找（此處不套用篩選）。")
add("gp_cell_empty", "**{x} → {y}**: chưa bài nào kiểm định cặp này.", "**{x} → {y}**: no paper tests this pair.",
    "**{x} → {y}**：沒有論文檢定這一對。")
add("gp_cell_thin", "**{x} → {y}**: bằng chứng mỏng ({n} bài).", "**{x} → {y}**: thin evidence ({n} paper).",
    "**{x} → {y}**：證據薄弱（{n} 篇）。")
add("gp_cell_some", "**{x} → {y}**: {n} bài.", "**{x} → {y}**: {n} papers.", "**{x} → {y}**：{n} 篇。")
add("gp_btn_cell_gaps", "Tìm gap cho cặp này", "Find gaps for this pair", "尋找這一對的缺口")
add("gp_btn_cell_gaps_help", "Mở tab Khoảng trống, lọc sẵn theo X và Y của ô này.",
    "Opens the Gaps view, already focused on this cell's X and Y.", "開啟「缺口」，並預先聚焦於此格的 X 與 Y。")
add("gp_focus", "🎯 Đang xem gap liên quan đến **{x} → {y}** (cùng cặp trước, rồi các gap có X hoặc Y).",
    "🎯 Showing gaps about **{x} → {y}** (the same pair first, then gaps that share X or Y).",
    "🎯 顯示與 **{x} → {y}** 相關的缺口（先列相同配對，再列共用 X 或 Y 的缺口）。")
add("gp_btn_focus_agent", "Hỏi agent về cặp này", "Ask the agent", "詢問代理")
add("gp_btn_focus_clear", "Bỏ tập trung", "Show all", "顯示全部")
add("gp_focus_none", "Thư viện chưa có dòng nào về cặp này.", "Your library has no row about this pair yet.",
    "您的文獻庫尚無關於這一對的資料列。")
add("gp_in_your_n", "Trong {n} bài của bạn:", "In your {n} papers:", "在您的 {n} 篇論文中：")

# ---------------------------------------------------------------- step 9a (FB-56): AI theme clustering
add("thm_suggest", "Gợi ý theme", "Suggest themes", "建議主題")
add("thm_suggest_help",
    "Một lần gọi AI đọc lý thuyết, trọng tâm nghiên cứu và các khái niệm của từng bài, đề xuất 3–5 theme theo khái niệm (mỗi theme ≥ 2 bài). Bạn xem trước rồi mới áp dụng; theme là nhãn nháp, sửa được.",
    "One AI call reads the theories, research focus and constructs of each paper and proposes 3–5 concept-centric themes (≥ 2 papers each). You see a preview before applying; themes are editable draft tags.",
    "一次 AI 呼叫讀取每篇論文的理論、研究重點與構念，提出 3–5 個以概念為中心的主題（每個 ≥ 2 篇）。套用前會先預覽；主題是可編輯的草稿標籤。")
add("thm_no_key", "Chưa có khóa API (OpenRouter hoặc Gemini). Thêm khóa ở Cài đặt › API & mô hình.",
    "No API key yet (OpenRouter or Gemini). Add one in Settings › API & models.",
    "尚無 API 金鑰（OpenRouter 或 Gemini）。請在「設定 › API 與模型」中新增。")
add("thm_running", "AI đang nhóm các bài thành theme…", "The AI is grouping the papers into themes…",
    "AI 正在將論文分組為主題…")
add("thm_failed", "Không gọi được AI: {err}", "The AI call failed: {err}", "AI 呼叫失敗：{err}")
add("thm_other", "Khác", "Other", "其他")
add("thm_preview_title", "Đề xuất của AI: {n} theme (chưa lưu)", "AI proposal: {n} themes (not saved yet)",
    "AI 建議：{n} 個主題（尚未儲存）")
add("thm_preview_note",
    "Python đã kiểm tra: mỗi bài thuộc tối đa một theme, theme dưới 2 bài và nhãn chỉ lặp lại phạm vi tổng quan bị loại (bài của chúng vào “Khác”). Lý do mỗi theme chỉ mô tả, không đánh giá.",
    "Checked by Python: each paper is in at most one theme; themes with fewer than 2 papers and labels that only repeat the review scope are refused (their papers go to “Other”). Each justification is descriptive only.",
    "已由 Python 檢查：每篇論文至多屬於一個主題；少於 2 篇的主題及只重複回顧範圍的標籤會被拒絕（其論文歸入「其他」）。每項理由僅為描述。")
add("thm_refused_scope", "Bỏ “{label}”: chỉ lặp lại phạm vi tổng quan.", "Refused “{label}”: it only repeats the review scope.",
    "已拒絕「{label}」：只重複回顧範圍。")
add("thm_refused_duplicate", "Bỏ “{label}”: trùng tên.", "Refused “{label}”: duplicate label.", "已拒絕「{label}」：標籤重複。")
add("thm_refused_too_few", "Bỏ “{label}”: dưới 2 bài.", "Refused “{label}”: fewer than 2 papers.",
    "已拒絕「{label}」：少於 2 篇。")
add("thm_refused_too_many", "Bỏ “{label}”: quá 5 theme.", "Refused “{label}”: more than 5 themes.",
    "已拒絕「{label}」：超過 5 個主題。")
add("thm_apply", "Áp dụng làm nhãn nháp", "Apply as draft tags", "套用為草稿標籤")
add("thm_discard", "Bỏ đề xuất", "Discard", "捨棄")
add("thm_applied", "Đã gắn theme nháp cho {n} bài. Bạn có thể đổi tên, gộp hoặc chuyển bài.",
    "Draft themes set on {n} papers. You can rename, merge or move papers.",
    "已為 {n} 篇論文設定草稿主題。您可以重新命名、合併或移動論文。")
add("thm_edit", "Sửa theme", "Edit themes", "編輯主題")
add("thm_edit_none", "Chưa có theme nào.", "No theme yet.", "尚無主題。")
add("thm_rename", "Đổi tên", "Rename", "重新命名")
add("thm_theme", "Theme", "Theme", "主題")
add("thm_new_name", "Tên mới", "New name", "新名稱")
add("thm_merge", "Gộp", "Merge", "合併")
add("thm_merge_src", "Gộp theme này…", "Merge this theme…", "將此主題…")
add("thm_merge_dst", "…vào theme này", "…into this theme", "…併入此主題")
add("thm_move", "Chuyển bài", "Move a paper", "移動論文")
add("thm_paper", "Bài", "Paper", "論文")
add("thm_move_to", "Sang theme", "To theme", "移至主題")
add("thm_move_help", "Gõ tên một theme có sẵn hoặc tên mới.", "Type an existing theme or a new name.",
    "輸入現有主題或新名稱。")
add("thm_renamed", "Đã đổi “{old}” thành “{new}”.", "Renamed “{old}” to “{new}”.", "已將「{old}」重新命名為「{new}」。")
add("thm_merged", "Đã gộp “{src}” vào “{dst}” ({n} bài).", "Merged “{src}” into “{dst}” ({n} papers).",
    "已將「{src}」併入「{dst}」（{n} 篇）。")
add("thm_moved", "Đã chuyển {ck} sang “{theme}”.", "Moved {ck} to “{theme}”.", "已將 {ck} 移至「{theme}」。")
add("thm_why", "Điểm chung: {why}", "What they share: {why}", "共同點：{why}")
add("thm_draft_note", "🤖 Nhãn nháp do AI đề xuất: hãy kiểm tra, đổi tên hoặc chuyển bài nếu cần.",
    "🤖 Draft tag proposed by the AI: check it, rename it or move papers when needed.",
    "🤖 由 AI 建議的草稿標籤：請檢查，必要時重新命名或移動論文。")

# ---------------------------------------------------------------- step 9c (FB-61): rationale stays with the user
add("ms_no_ai_rationale",
    "Research EZ chỉ ghép các dữ kiện đã kiểm chứng (số phiếu ủng hộ / ngược / không ý nghĩa và câu trích kèm trang). Lập luận lý thuyết cho từng giả thuyết là phần của bạn: AI không viết.",
    "Research EZ only assembles verified facts (support / contrast / ns votes and quotes with their page). The theoretical rationale of each hypothesis is yours: the AI does not write it.",
    "Research EZ 只彙整已驗證的事實（支持 / 相反 / 不顯著票數與附頁碼的引文）。每個假設的理論論證由您撰寫：AI 不會代寫。")
add("ms_rationale", "Lập luận của bạn (tự viết)", "Your rationale (your own words)", "您的論證（親自撰寫）")
add("ms_rationale_ph", "Vì sao bạn kỳ vọng quan hệ này? Lý thuyết nào, cơ chế nào…",
    "Why do you expect this relationship? Which theory, which mechanism…", "您為何預期此關係？依據哪個理論、哪種機制…")
add("ms_lab_rationale", "Lập luận của bạn", "Your rationale", "您的論證")
