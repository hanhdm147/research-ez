"""UI text added by feedback batches A and B (FB-10 to FB-31), in the 3 languages.

Kept apart from ui/v2/i18n.py so the batch is easy to review; i18n.py merges AB_TEXT into
V2_TEXT at import time (same keys in every language, same str.format params).
"""

from __future__ import annotations

VI, EN, ZH = "🇻🇳 Tiếng Việt", "🇬🇧 English", "🇹🇼 繁體中文"

AB_TEXT = {VI: {}, EN: {}, ZH: {}}


def add(key: str, vi: str, en: str, zh: str) -> None:
    AB_TEXT[VI][key], AB_TEXT[EN][key], AB_TEXT[ZH][key] = vi, en, zh


# ---------------------------------------------------------------- A1 (FB-11): exception-only review
add("rv_filter_flagged", "Cần kiểm tra", "Needs check", "需檢查")
add("flag_unverified", "Trích dẫn chưa xác minh", "Quote not verified", "引文未驗證")
add("flag_page_fixed", "Đã sửa trang", "Page corrected", "頁碼已更正")
add("flag_page_far", "Trang lệch > 1", "Page off by > 1", "頁碼差距 > 1")
add("flag_omnibus", "Câu tóm tắt nhiều kiểm định", "Summary sentence", "多項檢定摘要句")
add("flag_no_value", "Thiếu số liệu từ bảng", "No table value", "缺少表格數值")
add("rv_flag_intro",
    "Chỉ những dòng cần bạn quyết định mới hiện ở đây. Dòng có câu trích **VERIFIED** và cụ thể được tính tự động ({auto} dòng).",
    "Only rows that need your decision are listed here. Rows with a specific **VERIFIED** quote count automatically ({auto} rows).",
    "這裡只列出需要您決定的資料列。引文已 **VERIFIED** 且具體的資料列會自動計入（{auto} 列）。")
add("rv_flag_none", "Bài này không còn dòng nào cần kiểm tra.", "No row of this paper needs a check.",
    "本篇論文沒有需要檢查的資料列。")
add("rv_flags_label", "Lý do cần kiểm tra:", "Why it needs a check:", "需要檢查的原因：")
add("sb_line",
    "📄 {papers} bài · 🧪 {extracted} đã phân tích · ⚑ {flags} dòng chờ kiểm tra · ✅ {active} dòng đang dùng · 🕓 {provisional} dùng biến chưa xác nhận · 🙈 {hidden} bị ẩn",
    "📄 {papers} papers · 🧪 {extracted} extracted · ⚑ {flags} rows to check · ✅ {active} rows active · 🕓 {provisional} with unconfirmed variables · 🙈 {hidden} hidden",
    "📄 {papers} 篇論文 · 🧪 {extracted} 已分析 · ⚑ {flags} 列待檢查 · ✅ {active} 列使用中 · 🕓 {provisional} 使用未確認變數 · 🙈 {hidden} 隱藏")
add("sb_rejected", "{n} dòng bạn đã loại (không tính).", "{n} rows you rejected (not counted).",
    "{n} 列已被您排除（不計入）。")
add("prov_badge", "🕓 biến chưa xác nhận", "🕓 unconfirmed variable", "🕓 變數未確認")

# ---------------------------------------------------------------- B4 (FB-15, FB-19, FB-33): gap cards
add("pack_line", "Thư viện có: {d} kiểm định trực tiếp · {m} qua trung gian · {w} có điều tiết · {p} bài",
    "Library holds: {d} direct tests · {m} mediated · {w} moderated · {p} papers",
    "文獻庫中：{d} 項直接檢定 · {m} 項經中介 · {w} 項有調節 · {p} 篇論文")
add("pack_title", "Bằng chứng X → Y trong thư viện ({n} dòng)", "Evidence X → Y in the library ({n} rows)",
    "文獻庫中的 X → Y 證據（{n} 列）")
add("pack_c_role", "Loại", "Kind", "類型")
add("pack_c_sign", "Dấu", "Sign", "方向")
add("pack_c_via", "Qua / điều kiện", "Via / condition", "經由 / 條件")
add("pack_role_direct", "Trực tiếp", "Direct", "直接")
add("pack_role_mediated", "Trung gian", "Mediated", "中介")
add("pack_role_moderated", "Điều tiết", "Moderated", "調節")
add("qc_btn", "🔎 Kiểm tra OpenAlex (top 5)", "🔎 Check OpenAlex (top 5)", "🔎 檢查 OpenAlex（前 5 篇）")
add("qc_help", "Một lần tìm trên OpenAlex, không dùng AI: bạn tự đọc 5 bài gần nhất để xem khoảng trống đã có ai làm chưa.",
    "One OpenAlex search, no AI: read the 5 closest papers yourself to see whether the gap is already studied.",
    "在 OpenAlex 搜尋一次，不使用 AI：請自行閱讀最接近的 5 篇論文，判斷此缺口是否已有人研究。")
add("qc_reason", "Không kiểm tra được ({code}). Cần OpenAlex API key trong Cài đặt.",
    "Could not check ({code}). An OpenAlex API key is needed in Settings.",
    "無法檢查（{code}）。需要在設定中提供 OpenAlex API key。")
add("qc_meta", "{n} bài ngoài thư viện · truy vấn: “{q}” · {s} giây", "{n} papers outside the library · query: “{q}” · {s} s",
    "{n} 篇文獻庫外的論文 · 查詢：「{q}」· {s} 秒")
add("qc_rank_unknown", "xếp hạng: không rõ", "ranking: unknown", "排名：不明")
add("qc_sources",
    "Xếp hạng: ABDC lấy từ OpenAlex (trực tiếp); FT50 / UTD24 / AIS / du lịch và SSCI từ danh sách nhỏ của REZ (2026). Không có SSCI = không rõ, không phải “không thuộc SSCI”.",
    "Rankings: ABDC from OpenAlex (live); FT50 / UTD24 / AIS / tourism and SSCI from REZ's small list (2026). No SSCI badge = unknown, not “not SSCI”.",
    "排名：ABDC 來自 OpenAlex（即時）；FT50 / UTD24 / AIS / 觀光期刊與 SSCI 來自 REZ 的小型清單（2026）。沒有 SSCI 標記 = 不明，並非「不屬於 SSCI」。")

# ---------------------------------------------------------------- B1 (FB-20): review scope
add("scope_title", "Phạm vi tổng quan", "Review scope", "文獻回顧範圍")
add("scope_body",
    "Hai dòng ngắn giúp REZ giữ khoảng trống trong đúng câu hỏi tổng quan của bạn: dùng khi tìm trên OpenAlex và khi AI viết thẻ gap.",
    "Two short lines keep REZ's gaps inside your review question: used in OpenAlex searches and when the AI writes gap cards.",
    "兩行簡短文字讓 REZ 的研究缺口維持在您的回顧問題內：用於 OpenAlex 搜尋及 AI 撰寫缺口卡片時。")
add("scope_topic", "Chủ đề tổng quan", "Review topic", "回顧主題")
add("scope_topic_ph", "vd. chấp nhận AI tạo sinh trong du lịch", "e.g. generative AI adoption in tourism",
    "例如：觀光業採用生成式 AI")
add("scope_dv", "Biến phụ thuộc chính (DV)", "Focal outcome (DV)", "主要依變數（DV）")
add("scope_dv_ph", "vd. ý định sử dụng", "e.g. intention to use", "例如：使用意圖")
add("scope_save", "Lưu phạm vi", "Save scope", "儲存範圍")
add("scope_saved", "Đã lưu phạm vi.", "Scope saved.", "範圍已儲存。")

# ---------------------------------------------------------------- B2 (FB-17): four workspace screens
add("nav_fix", "2. Cần kiểm tra", "2. Fix flags", "2. 修正待查")
add("fix_caption",
    "Chỉ những gì cần bạn quyết định: dòng quan hệ bị đánh dấu, và biến chưa gom vào khái niệm (construct).",
    "Only what needs your decision: flagged relationship rows, and variables not yet grouped into constructs.",
    "只列出需要您決定的項目：被標記的關係列，以及尚未歸入構念（construct）的變數。")
add("fix_view", "Loại sửa", "Kind of fix", "修正類型")
add("fix_view_rows", "Dòng cần xem", "Flagged rows", "待查關係列")
add("fix_view_variables", "Gom biến", "Group variables", "歸併變數")
add("nav_evidence", "3. Bằng chứng & gap", "3. Evidence & gaps", "3. 證據與缺口")
add("ev_caption",
    "Bản đồ bằng chứng của thư viện, các khoảng trống do Python tính ra (bạn duyệt từng cái), và bảng TCCM.",
    "The evidence map of your library, the gaps Python computed (you approve each one), and the TCCM table.",
    "文獻庫的證據地圖、由 Python 計算的研究缺口（由您逐一核准），以及 TCCM 表。")
add("ev_view", "Xem", "View", "檢視")
add("ev_view_map", "Bản đồ", "Map", "地圖")
add("ev_view_gaps", "Khoảng trống", "Gaps", "缺口")
add("ev_view_tccm", "Bảng TCCM", "TCCM table", "TCCM 表")
add("ready_line", "Thư viện hiện đủ cho:", "Your library supports now:", "文獻庫目前足以支援：")
add("ready_method", "gap phương pháp", "method gaps", "方法缺口")
add("ready_author", "gap tác giả nêu", "author-stated gaps", "作者提出的缺口")
add("ready_thin", "quan hệ ít bằng chứng", "thin evidence", "證據不足的關係")
add("ready_mechanism", "thiếu cơ chế", "missing mechanism", "缺少機制")
add("ready_conflict", "kết quả trái chiều", "conflicting results", "結果矛盾")
add("ready_context", "gap bối cảnh", "context gaps", "情境缺口")
add("ready_untested", "quan hệ chưa kiểm định", "untested links", "未檢定的關係")
add("tccm_empty", "Chưa có bài nào được phân tích.", "No paper has been analyzed yet.", "尚無已分析的論文。")
add("tccm_intro",
    "{n} bài đã phân tích. TCCM = Lý thuyết, Bối cảnh, Đặc điểm (biến), Phương pháp. “không rõ” = bài không ghi.",
    "{n} analyzed papers. TCCM = Theory, Context, Characteristics (variables), Methodology. “unknown” = the paper does not say.",
    "{n} 篇已分析論文。TCCM = 理論、情境、特徵（變數）、方法。「不明」= 論文未說明。")
add("tccm_unknown", "không rõ", "unknown", "不明")
add("tccm_csv", "⬇️ Tải CSV", "⬇️ Download CSV", "⬇️ 下載 CSV")
add("tccm_json", "⬇️ Tải JSON", "⬇️ Download JSON", "⬇️ 下載 JSON")
for _k, _vi, _en, _zh in (
        ("citekey", "Bài", "Paper", "論文"), ("year", "Năm", "Year", "年份"), ("theory", "Lý thuyết", "Theory", "理論"),
        ("country", "Quốc gia", "Country", "國家"), ("sample_n", "Cỡ mẫu", "Sample N", "樣本數"),
        ("data_year", "Năm dữ liệu", "Data year", "資料年份"), ("design", "Thiết kế", "Design", "研究設計"),
        ("cross_sectional", "Cắt ngang", "Cross-sectional", "橫斷面"),
        ("outcome_class", "Loại kết quả", "Outcome class", "結果類別"), ("controls", "Biến kiểm soát", "Controls", "控制變數"),
        ("antecedents", "Tiền tố", "Antecedents", "前因"), ("mediators", "Trung gian", "Mediators", "中介"),
        ("moderators", "Điều tiết", "Moderators", "調節"), ("outcomes", "Kết quả", "Outcomes", "結果")):
    add("tccm_c_" + _k, _vi, _en, _zh)
add("nav_model", "4. Mô hình", "4. Research model", "4. 研究模型")
add("nav_library", "1. Bài báo", "1. Papers", "1. 論文")
add("md_caption",
    "Từ một gap bạn đã duyệt: dựng mô hình, xem bằng chứng cho từng giả thuyết, sửa và tải Word / Excel.",
    "From a gap you approved: build the model, see the evidence for each hypothesis, edit it and download Word / Excel.",
    "從您核准的缺口：建立模型、查看每個假設的證據、編輯並下載 Word / Excel。")
add("md_no_gaps", "Chưa có gap nào được duyệt. Hãy duyệt một gap ở màn hình 3 trước.",
    "No gap approved yet. Approve a gap on screen 3 first.", "尚未核准任何缺口。請先在第 3 個畫面核准一個缺口。")
add("job_kind_model", "Dựng mô hình nghiên cứu", "Building the research model", "建立研究模型")

# ---------------------------------------------------------------- A3 / A5 / A6: new gap kinds and reasons
add("gaptype_4", "Phương pháp", "Method", "方法")
add("gapr_pair_lookup",
    "Thư viện có {direct} kiểm định trực tiếp, {mediated} qua trung gian, {moderated} có điều tiết ({n_papers} bài).",
    "The library has {direct} direct, {mediated} mediated and {moderated} moderated tests ({n_papers} papers).",
    "文獻庫有 {direct} 項直接、{mediated} 項中介、{moderated} 項調節檢定（{n_papers} 篇）。")
add("gapr_thin_evidence",
    "Ít bằng chứng: {direct} kiểm định trực tiếp, {mediated} trung gian, {moderated} điều tiết từ {n_papers} bài.",
    "Thin evidence: {direct} direct, {mediated} mediated, {moderated} moderated tests from {n_papers} papers.",
    "證據不足：{n_papers} 篇論文中有 {direct} 項直接、{mediated} 項中介、{moderated} 項調節檢定。")
add("gapr_missing_mechanism", "{n_papers} bài kiểm định X → Y nhưng chưa bài nào kiểm định cơ chế (trung gian).",
    "{n_papers} papers test X → Y, but none tests the mechanism (a mediator).",
    "{n_papers} 篇論文檢定 X → Y，但沒有一篇檢定其機制（中介）。")
add("gapr_design_dominance", "{n}/{n_coded} bài ({share}%) dùng cùng thiết kế {value}.",
    "{n}/{n_coded} papers ({share}%) use the same design {value}.", "{n}/{n_coded} 篇（{share}%）使用相同設計 {value}。")
add("gapr_cross_sectional", "{n}/{n_coded} bài ({share}%) là dữ liệu cắt ngang {value}.",
    "{n}/{n_coded} papers ({share}%) use cross-sectional data {value}.", "{n}/{n_coded} 篇（{share}%）使用橫斷面資料 {value}。")
add("gapr_intention_only", "{n}/{n_coded} bài ({share}%) chỉ đo ý định, không đo hành vi thực {value}.",
    "{n}/{n_coded} papers ({share}%) measure intention only, not actual behaviour {value}.",
    "{n}/{n_coded} 篇（{share}%）只測量意圖，未測量實際行為 {value}。")
add("gapr_corpus_country", "{n}/{n_coded} bài ({share}%) lấy mẫu tại {value}.",
    "{n}/{n_coded} papers ({share}%) sample in {value}.", "{n}/{n_coded} 篇（{share}%）的樣本來自 {value}。")
add("gapr_author_stated", "Tác giả tự nêu (chủ đề {theme}): {mentioned}.", "Stated by the authors (theme {theme}): {mentioned}.",
    "作者自行指出（主題 {theme}）：{mentioned}。")
add("gapr_author_theme", "{n} câu hạn chế / hướng nghiên cứu từ {n_papers} bài cùng chủ đề {theme}.",
    "{n} limitation / future-research statements from {n_papers} papers share the theme {theme}.",
    "{n_papers} 篇論文的 {n} 則限制／未來研究陳述屬於同一主題 {theme}。")

# ---------------------------------------------------------------- FB-53 (spec v2): support labels
add("sup_fits_title", "Research EZ hợp với loại bài nào?", "Which papers does Research EZ fit?",
    "Research EZ 適合哪些論文？")
add("sup_fits_good", "Phù hợp nhất: bài định lượng kiểm định giả thuyết (khảo sát/SEM, hồi quy, thực nghiệm).",
    "Works best for: Quantitative papers testing hypotheses (surveys/SEM, regression, experiments).",
    "最適合：檢定假設的量化論文（問卷/SEM、迴歸、實驗）。")
add("sup_fits_partial", "Hỗ trợ một phần: bài dữ liệu thứ cấp/panel và bài hỗn hợp, hãy xem các dòng bị đánh dấu.",
    "Partial support: Archival/panel and mixed-method papers, check flagged rows.",
    "部分支援：次級資料/追蹤資料與混合方法論文，請檢查被標記的資料列。")
add("sup_fits_none", "Không dành cho: bài định tính, khái niệm, tổng quan hoặc chỉ có toán.",
    "Not for: Qualitative, conceptual, review, or math-only papers.", "不適用：質性、概念性、文獻回顧或純數學論文。")
add("sup_good", "Hỗ trợ", "Supported", "支援")
add("sup_partial", "Một phần", "Partial", "部分")
add("sup_none", "Loại ra", "Excluded", "排除")
add("sup_unknown", "Chưa rõ", "Unknown", "不明")
add("sup_why_good", "Có giả thuyết định lượng. Được tính vào gap.", "Quantitative hypotheses found. Counted in gaps.",
    "找到量化假設。計入缺口。")
add("sup_why_partial", "Thiết kế hỗn hợp hoặc dữ liệu thứ cấp. Được tính; hãy xem các dòng bị đánh dấu.",
    "Mixed or archival design. Counted; review flagged rows.", "混合或次級資料設計。計入；請檢查被標記的資料列。")
add("sup_why_none", "Không thấy kiểm định giả thuyết thống kê. Không tính (bấm để đổi).",
    "No statistical hypothesis tests found. Not counted (click to change).", "未找到統計假設檢定。不計入（點擊可更改）。")
add("sup_cue_quant_hypotheses", "Thiết kế định lượng và có dòng giả thuyết.", "Quantitative design with hypothesis rows.",
    "量化設計且有假設資料列。")
add("sup_cue_mixed_or_archival", "Thiết kế dữ liệu thứ cấp / QCA / phân tích gộp.", "Archival / QCA / meta-analysis design.",
    "次級資料 / QCA / 統合分析設計。")
add("sup_cue_no_statistical_tests", "Thiết kế định tính hoặc khái niệm, không có dòng kiểm định.",
    "Qualitative or conceptual design, no test rows.", "質性或概念性設計，沒有檢定資料列。")
add("sup_cue_no_design_rows_found", "Không có nhãn thiết kế nhưng có dòng kiểm định.", "No design label, but test rows were found.",
    "沒有設計標籤，但找到檢定資料列。")
add("sup_cue_no_design_no_rows", "Không có nhãn thiết kế và không có dòng kiểm định.", "No design label and no test rows.",
    "沒有設計標籤，也沒有檢定資料列。")
add("sup_cue_qualitative_with_rows", "Nhãn là định tính nhưng AI vẫn tìm thấy dòng kiểm định.",
    "Labelled qualitative, but test rows were found.", "標為質性，但找到檢定資料列。")
add("sup_cue_no_hypothesis_rows", "Thiết kế định lượng nhưng không tìm thấy dòng giả thuyết nào.",
    "Quantitative design, but no hypothesis row was found.", "量化設計，但未找到任何假設資料列。")
add("sup_low", "chưa chắc, hãy kiểm tra", "unsure, please check", "不確定，請檢查")
add("sup_overridden", "bạn đã đổi (tự động: {auto})", "changed by you (automatic: {auto})", "已由您更改（自動：{auto}）")
add("sup_change", "Đổi nhãn", "Change label", "更改標籤")
add("sup_unsure_title", "📄 {n} bài có nhãn hỗ trợ chưa chắc", "📄 {n} papers with an unsure support label",
    "📄 {n} 篇論文的支援標籤不確定")
add("sup_gap_note", "Lưu ý: {x}/{n} bài là “một phần” hoặc “loại ra”. Số gap dùng {k} bài được tính.",
    "Note: {x} of {n} papers are partial or excluded. Gap counts use {k} included studies.",
    "注意：{n} 篇中有 {x} 篇為部分支援或已排除。缺口計數使用 {k} 篇納入的研究。")
add("col_support", "Mức hỗ trợ", "Support", "支援程度")

# ---------------------------------------------------------------- B3 (FB-18): model studio
add("md_view", "Cách dựng", "How to build", "建立方式")
add("md_view_gap", "Từ gap đã duyệt", "From an approved gap", "從已核准缺口")
add("md_view_studio", "Xưởng mô hình", "Model studio", "模型工作室")
add("ms_intro",
    "Chọn biến phụ thuộc chính (DV) và lý thuyết, bấm “Điền từ thư viện”, rồi sửa bảng: mỗi dòng là một giả thuyết. Sơ đồ và phiếu bằng chứng cập nhật ngay.",
    "Pick the focal outcome (DV) and a theory, click “Fill from library”, then edit the table: one row = one hypothesis. The diagram and the evidence votes update at once.",
    "選擇主要依變數（DV）與理論，點「從文獻庫填入」，再編輯表格：每一列即一個假設。圖與證據票數會即時更新。")
add("ms_no_tests", "Chưa có quan hệ nào được tính. Hãy duyệt quan hệ và xác nhận biến trước.",
    "No relationship counts yet. Review relationships and confirm variables first.",
    "尚無計入的關係。請先審核關係並確認變數。")
add("ms_dv", "Biến phụ thuộc chính (DV)", "Focal outcome (DV)", "主要依變數（DV）")
add("ms_theory", "Lý thuyết chính", "Main theory", "主要理論")
add("ms_theory_none", "(chưa chọn)", "(none)", "（未選）")
add("ms_fill", "📥 Điền từ thư viện", "📥 Fill from library", "📥 從文獻庫填入")
add("ms_fill_help", "Thay bảng bằng các tiền tố của DV có trong thư viện (nhiều bài nhất trước).",
    "Replace the table with the DV's antecedents found in the library (most papers first).",
    "以文獻庫中此 DV 的前因取代表格（論文最多者優先）。")
add("ms_c_kind", "Loại", "Kind", "類型")
add("ms_c_x", "X", "X", "X")
add("ms_c_y", "Y", "Y", "Y")
add("ms_c_via", "Trung gian / điều tiết", "Mediator / moderator", "中介 / 調節")
add("ms_c_via_help", "Bắt buộc với dòng trung gian hoặc điều tiết.", "Needed for a mediation or moderation row.",
    "中介或調節列必填。")
add("ms_c_direction", "Chiều", "Direction", "方向")
add("ms_c_direction_help",
    "+ / − / khác biệt nhóm. Để trống: REZ lấy chiều đa số trong thư viện (không có thì “+”, bạn tự cam kết).",
    "+ / − / group difference. Left empty: REZ takes the library's majority sign (none: “+”, you commit to it).",
    "+ / − / 組間差異。留空：REZ 採用文獻庫中多數的方向（無資料時為「+」，由您確認）。")
add("ms_c_theory", "Lý thuyết", "Theory", "理論")
add("ms_title", "Tên mô hình", "Model title", "模型名稱")
add("ms_title_default", "Mô hình các yếu tố ảnh hưởng đến {dv}", "A model of the antecedents of {dv}", "{dv} 的前因模型")
add("ms_question", "Câu hỏi nghiên cứu", "Research question", "研究問題")
add("ms_controls", "Biến kiểm soát (từ các bài trong thư viện)", "Control variables (from the library's papers)",
    "控制變數（來自文獻庫論文）")
add("ms_controls_help", "Mỗi biến kèm một dòng lý do: bao nhiêu bài đã kiểm soát nó.",
    "Each comes with a one-line reason: how many papers controlled for it.", "每個變數附一行理由：有多少論文控制了它。")
add("ms_problem_incomplete", "Dòng {row}: thiếu X hoặc Y.", "Row {row}: X or Y is missing.", "第 {row} 列：缺少 X 或 Y。")
add("ms_problem_self_loop", "Dòng {row}: X và Y trùng nhau.", "Row {row}: X and Y are the same.", "第 {row} 列：X 與 Y 相同。")
add("ms_problem_missing_via", "Dòng {row}: cần tên biến trung gian / điều tiết.",
    "Row {row}: the mediator / moderator is missing.", "第 {row} 列：缺少中介／調節變數。")
add("ms_problem_duplicate", "Dòng {row}: trùng với dòng khác.", "Row {row}: same as another row.", "第 {row} 列：與另一列重複。")
add("ms_empty", "Bảng chưa có giả thuyết nào.", "The table has no hypothesis yet.", "表格尚無假設。")
add("ms_legend",
    "🟢 lặp lại (≥ 2 bài ủng hộ) · 🟡 ít (1 bài) · 🔴 trái chiều · ⚪ mới: cần lập luận lý thuyết. ✔ ủng hộ / ✘ ngược chiều / ns không ý nghĩa.",
    "🟢 replicated (≥ 2 papers support) · 🟡 thin (1 paper) · 🔴 mixed · ⚪ new: needs theoretical justification. ✔ support / ✘ contrast / ns not significant.",
    "🟢 重複驗證（≥ 2 篇支持）· 🟡 證據少（1 篇）· 🔴 結果分歧 · ⚪ 新：需要理論論證。✔ 支持 / ✘ 相反 / ns 不顯著。")
add("ms_st_replicated", "Lặp lại", "Replicated", "重複驗證")
add("ms_st_thin", "Ít bằng chứng", "Thin", "證據少")
add("ms_st_mixed", "Trái chiều", "Mixed", "分歧")
add("ms_st_new", "Mới", "New", "新")
add("ms_new_note", "Thư viện chưa có dòng nào cho giả thuyết này: cần lập luận lý thuyết và trích dẫn ngoài.",
    "No library row tests this hypothesis: it needs a theoretical justification and outside citations.",
    "文獻庫沒有檢定此假設的資料列：需要理論論證與外部引用。")
add("ms_support_papers", "Ủng hộ: {papers}", "Support: {papers}", "支持：{papers}")
add("ms_contrast_papers", "Ngược chiều / không ý nghĩa: {papers}", "Contrast / not significant: {papers}",
    "相反／不顯著：{papers}")
add("ms_scales", "Nguồn thang đo ({n})", "Measurement sources ({n})", "量表來源（{n}）")
add("ms_scales_note", "Thang đo lấy từ bài và trang PDF có kết quả dùng nó; số câu hỏi (items) chưa được trích.",
    "Measures come from the paper and PDF page of a result that uses them; the number of items is not extracted yet.",
    "量表取自使用它的結果所在論文與 PDF 頁；題項數尚未擷取。")
add("ms_xlsx", "⬇️ Excel", "⬇️ Excel", "⬇️ Excel")
add("ms_docx", "⬇️ Word", "⬇️ Word", "⬇️ Word")
add("ms_bib", "⬇️ .bib", "⬇️ .bib", "⬇️ .bib")
for _k, _vi, _en, _zh in (
        ("model", "Mô hình", "Model", "模型"), ("hypotheses", "Giả thuyết", "Hypotheses", "假設"),
        ("measures", "Thang đo", "Measures", "量表"), ("theories", "Lý thuyết", "Theories", "理論"),
        ("methods", "Phương pháp", "Methods", "方法"), ("citations", "Trích dẫn", "Citations", "引用"),
        ("id", "Mã", "ID", "編號"), ("text", "Giả thuyết", "Hypothesis", "假設"), ("theory", "Lý thuyết", "Theory", "理論"),
        ("construct", "Khái niệm", "Construct", "構念"), ("variable", "Biến", "Variable", "變數"),
        ("measure", "Thang đo", "Measure", "量表"), ("paper", "Bài", "Paper", "論文"), ("page", "Trang", "Page", "頁"),
        ("quote", "Câu trích", "Quote", "引文"), ("method", "Phương pháp", "Method", "方法"),
        ("n_tests", "Số kiểm định", "Tests", "檢定數"), ("title", "Tên", "Title", "名稱"),
        ("question", "Câu hỏi nghiên cứu", "Research question", "研究問題"),
        ("no_measure", "chưa có thang đo trong thư viện", "no measure in the library", "文獻庫中無量表"),
        ("note", "Bản nháp do Research EZ dựng từ thư viện; bạn chịu trách nhiệm lập luận cuối cùng.",
         "Draft built by Research EZ from your library; the final argument is yours.",
         "由 Research EZ 根據您的文獻庫建立的草稿；最終論證由您負責。"),
        ("note_label", "Ghi chú", "Note", "備註"), ("support", "Bằng chứng", "Evidence", "證據"),
        ("query", "Truy vấn tìm kiếm", "Search query", "搜尋查詢"), ("controls", "Biến kiểm soát", "Controls", "控制變數"),
        ("control", "Biến kiểm soát", "Control", "控制變數"), ("reason", "Lý do", "Reason", "理由"),
        ("votes", "Phiếu bằng chứng", "Evidence votes", "證據票數"), ("status", "Trạng thái", "Status", "狀態"),
        ("vote", "Ủng hộ / ngược / ns", "Support / contrast / ns", "支持 / 相反 / ns"),
        ("st_tested", "Đã kiểm định", "Tested", "已檢定"), ("st_legs_only", "Chỉ có từng nhánh", "Legs only", "僅有分段"),
        ("st_needs_citation", "Cần trích dẫn", "Needs citation", "需要引用"),
        ("st_replicated", "Lặp lại", "Replicated", "重複驗證"), ("st_thin", "Ít bằng chứng", "Thin", "證據少"),
        ("st_mixed", "Trái chiều", "Mixed", "分歧"), ("st_new", "Mới", "New", "新")):
    add("ms_lab_" + _k, _vi, _en, _zh)

# ---------------------------------------------------------------- FB-31 / FB-32: "AI is working" diagram
add("flow_title", "🤖 AI đang làm việc", "🤖 AI at work", "🤖 AI 運作中")
for _flow, _node, _vi, _en, _zh in (
        ("analysis", "read", "Đọc PDF", "Read the PDF", "讀取 PDF"),
        ("analysis", "model", "Gọi mô hình AI", "Ask the AI model", "呼叫 AI 模型"),
        ("analysis", "answer", "Nhận kết quả", "Receive the answer", "接收結果"),
        ("analysis", "check", "Tự kiểm tra", "Self-check", "自我檢查"),
        ("agent", "router", "Hiểu câu hỏi", "Read the question", "理解問題"),
        ("agent", "query", "Python tìm gap", "Python finds gaps", "Python 尋找缺口"),
        ("agent", "write_card", "AI viết thẻ gap", "AI writes the card", "AI 撰寫缺口卡"),
        ("agent", "approval", "Chờ bạn duyệt", "Waits for you", "等待您核准"),
        ("model", "load", "Dựng cấu trúc", "Build the structure", "建立結構"),
        ("model", "write", "AI viết giả thuyết", "AI writes hypotheses", "AI 撰寫假設"),
        ("model", "approval", "Chờ bạn duyệt", "Waits for you", "等待您核准"),
        ("norm", "batch", "AI gợi ý khái niệm", "AI suggests constructs", "AI 建議構念"),
        ("fam", "batch", "AI gợi ý nhóm", "AI suggests families", "AI 建議群組")):
    add(f"flow_{_flow}_{_node}", _vi, _en, _zh)

# ---------------------------------------------------------------- FB-40 / FB-42: exports
add("dl_title", "Nhật ký quyết định và xuất dữ liệu", "Decision log and exports", "決策紀錄與匯出")
add("dl_body",
    "Mọi quyết định của bạn (duyệt dòng, xác nhận biến, đổi nhãn hỗ trợ, duyệt gap) trong một bảng, để ghi vào phần phương pháp. Kèm file .bib của cả thư viện.",
    "Every decision you made (rows approved, variables confirmed, support labels changed, gaps approved) in one table, for your methods section. Plus a .bib of the whole library.",
    "您做過的所有決定（核准資料列、確認變數、更改支援標籤、核准缺口）彙整成一張表，可用於方法章節。另附整個文獻庫的 .bib。")
add("dl_csv", "⬇️ Nhật ký CSV", "⬇️ Log CSV", "⬇️ 紀錄 CSV")
add("dl_json", "⬇️ Nhật ký JSON", "⬇️ Log JSON", "⬇️ 紀錄 JSON")
add("dl_bib", "⬇️ Thư viện .bib", "⬇️ Library .bib", "⬇️ 文獻庫 .bib")
add("col_design_n", "Thiết kế · N", "Design · N", "設計 · N")
add("col_design_n_help", "Thiết kế nghiên cứu và cỡ mẫu do AI trích từ bài (prompt v5.1).",
    "Study design and sample size extracted from the paper (prompt v5.1).", "由 AI 從論文擷取的研究設計與樣本數（提示 v5.1）。")

# ---------------------------------------------------------------- "?" help of the four screens (B2)
add("help_page_fix",
    "**2. Cần kiểm tra** chỉ hiện những gì cần bạn quyết định.\n\n- **Dòng cần xem**: dòng có câu trích chưa xác minh, trang bị sửa, hoặc câu tóm tắt nhiều kiểm định. Dòng VERIFIED cụ thể đã được tính tự động.\n- **Gom biến**: xác nhận biến thuộc khái niệm (construct) nào. Biến chưa xác nhận vẫn được tính tạm (🕓).\n- Bài có nhãn hỗ trợ chưa chắc hiện ở trên cùng.",
    "**2. Fix flags** shows only what needs your decision.\n\n- **Flagged rows**: rows whose quote is not verified, whose page was corrected, or that are summary sentences. Specific VERIFIED rows already count.\n- **Group variables**: confirm which construct each variable belongs to. Unconfirmed variables still count provisionally (🕓).\n- Papers with an unsure support label are listed at the top.",
    "**2. 修正待查** 只列出需要您決定的項目。\n\n- **待查關係列**：引文未驗證、頁碼被更正或為多項檢定摘要句的資料列。具體且 VERIFIED 的資料列已自動計入。\n- **歸併變數**：確認每個變數屬於哪個構念。未確認的變數仍暫時計入（🕓）。\n- 支援標籤不確定的論文列在最上方。")
add("help_page_evidence",
    "**3. Bằng chứng & gap**: Python vẽ những gì các bài đã kiểm định và tìm khoảng trống (không dùng AI).\n\n- Dòng “Thư viện hiện đủ cho” cho biết loại gap nào đáng tin với số bài hiện có.\n- **Bản đồ**, **Khoảng trống** (ứng viên + chat với agent, bạn duyệt từng thẻ), **Bảng TCCM** (Lý thuyết, Bối cảnh, Đặc điểm, Phương pháp).",
    "**3. Evidence & gaps**: Python draws what the papers tested and finds gaps (no AI).\n\n- The “Your library supports now” line says which gap kinds are trustworthy with the papers you have.\n- **Map**, **Gaps** (candidates + the agent chat, you approve each card), **TCCM table** (Theory, Context, Characteristics, Methodology).",
    "**3. 證據與缺口**：由 Python 畫出論文檢定過的內容並找出缺口（不用 AI）。\n\n- 「文獻庫目前足以支援」一行說明以現有論文數，哪些缺口類型可信。\n- **地圖**、**缺口**（候選＋代理對話，由您逐一核准）、**TCCM 表**（理論、情境、特徵、方法）。")
add("help_page_model",
    "**4. Mô hình nghiên cứu**\n\n- **Xưởng mô hình**: chọn DV và lý thuyết, sửa bảng (mỗi dòng một giả thuyết); sơ đồ tô màu theo bằng chứng, phiếu ✔ ủng hộ / ✘ ngược / ns, biến kiểm soát, nguồn thang đo; tải Excel, Word, .bib.\n- **Từ gap đã duyệt**: AI viết câu giả thuyết cho một gap bạn đã duyệt, bạn duyệt lại trước khi lưu.",
    "**4. Research model**\n\n- **Model studio**: pick the DV and a theory, edit the table (one row = one hypothesis); the diagram is coloured by evidence, with ✔ support / ✘ contrast / ns votes, controls and measurement sources; download Excel, Word, .bib.\n- **From an approved gap**: the AI writes the hypotheses for a gap you approved, and you review them before saving.",
    "**4. 研究模型**\n\n- **模型工作室**：選擇 DV 與理論並編輯表格（每列一個假設）；圖依證據上色，附 ✔ 支持 / ✘ 相反 / ns 票數、控制變數與量表來源；可下載 Excel、Word、.bib。\n- **從已核准缺口**：AI 為您核准的缺口撰寫假設，儲存前由您審核。")

# ---------------------------------------------------------------- redesign batch 1 (FB-57, FB-58, FB-59; 2026-12-04)
add("fix_view_check", "⚑ Cần xem ({n})", "⚑ To check ({n})", "⚑ 待查（{n}）")
add("fix_view_spot", "🎲 Kiểm ngẫu nhiên", "🎲 Spot-check", "🎲 隨機抽查")
add("fix_view_all", "Mọi dòng", "All rows", "全部資料列")
add("fix_view_table", "Bảng đầy đủ", "Full table", "完整表格")
add("rv_paper_line", "{ck} · ⚑ {check} · ✅ {appr}/{n}", "{ck} · ⚑ {check} · ✅ {appr}/{n}",
    "{ck} · ⚑ {check} · ✅ {appr}/{n}")
add("rv_model_expander", "🧭 Research model của bài (bấm để mở)", "🧭 The paper's research model (click to open)",
    "🧭 本篇論文的研究模型（點擊展開）")
add("rv_flag_intro2",
    "{n} dòng cần bạn quyết định. Các dòng khác đã được tính tự động (🤖): câu trích tìm thấy trong PDF, hoặc câu tóm tắt có số liệu từ bảng.",
    "{n} rows need your decision. The other rows already count (🤖): their quote was found in the PDF, or a summary sentence has its table value.",
    "{n} 列需要您決定。其他資料列已自動計入（🤖）：引文已在 PDF 中找到，或摘要句附有表格數值。")
add("rv_check_none", "✅ Không còn dòng nào cần kiểm tra. Bạn có thể xem 🎲 Kiểm ngẫu nhiên để tự tin hơn.",
    "✅ Nothing left to check. Open 🎲 Spot-check if you want to look at a few auto-approved rows.",
    "✅ 沒有需要檢查的資料列。如想更安心，可開啟 🎲 隨機抽查。")
add("rv_spot_intro", "{n} dòng ngẫu nhiên trong {auto} dòng được duyệt tự động. Nếu dòng nào sai, bấm ✖ để loại.",
    "{n} random rows out of {auto} auto-approved rows. If one is wrong, press ✖ to reject it.",
    "從 {auto} 列自動核准的資料列中隨機抽出 {n} 列。若有錯誤，按 ✖ 排除。")
add("rv_spot_new", "Lấy mẫu khác", "New sample", "重新抽樣")
add("rv_spot_none", "Chưa có dòng nào được duyệt tự động.", "No row was approved automatically yet.",
    "尚無自動核准的資料列。")
add("rv_auto_badge", "duyệt tự động", "auto-approved", "自動核准")
add("rv_state_auto", "Dòng này được duyệt tự động (câu trích có trong PDF). Bấm ✖ nếu thấy sai.",
    "This row was approved automatically (its quote is in the PDF). Press ✖ if it is wrong.",
    "此列已自動核准（引文在 PDF 中）。若有錯誤請按 ✖。")
add("rv_state_rejected", "Bạn đã loại dòng này (không tính).", "You rejected this row (not counted).",
    "您已排除此列（不計入）。")
add("rv_edit_inline", "Sửa dòng này", "Edit this row", "編輯此列")
add("rv_e_x", "X (biến độc lập)", "X (independent variable)", "X（自變數）")
add("rv_e_y", "Y (biến phụ thuộc)", "Y (dependent variable)", "Y（依變數）")
add("rv_e_sign", "Kết quả", "Result", "結果")
add("rv_e_role", "Vai trò", "Role", "角色")
add("rv_e_page", "Trang PDF", "PDF page", "PDF 頁碼")
add("rv_e_med", "Trung gian (M)", "Mediator (M)", "中介（M）")
add("rv_e_mod", "Điều tiết (W)", "Moderator (W)", "調節（W）")
add("rv_e_save", "Lưu", "Save", "儲存")
add("rv_edit_saved", "Đã lưu {n} thay đổi · kiểm tra lại {m} câu trích.", "Saved {n} changes · {m} quotes checked again.",
    "已儲存 {n} 項變更 · 重新檢查 {m} 句引文。")
add("rv_edit_nothing", "Không có gì thay đổi.", "Nothing changed.", "沒有變更。")
add("sb_line",
    "📄 {papers} bài · 🧪 {extracted} đã phân tích · ⚑ {flags} dòng cần xem · ✅ {active} dòng đang dùng (🤖 {auto} tự động) · 🕓 {provisional} dùng biến chưa xác nhận · 🙈 {hidden} bị ẩn",
    "📄 {papers} papers · 🧪 {extracted} extracted · ⚑ {flags} rows to check · ✅ {active} rows active (🤖 {auto} auto) · 🕓 {provisional} with unconfirmed variables · 🙈 {hidden} hidden",
    "📄 {papers} 篇論文 · 🧪 {extracted} 已分析 · ⚑ {flags} 列待查 · ✅ {active} 列使用中（🤖 {auto} 自動）· 🕓 {provisional} 使用未確認變數 · 🙈 {hidden} 隱藏")
add("help_page_fix",
    "**2. Cần kiểm tra** chỉ hiện những gì cần bạn quyết định.\n\n- **⚑ Cần xem**: dòng có câu trích chưa tìm thấy trong PDF, trang bị sửa với độ khớp thấp, hoặc câu tóm tắt thiếu số liệu từ bảng. Các dòng khác được duyệt tự động (🤖).\n- **🎲 Kiểm ngẫu nhiên**: 5 dòng được duyệt tự động, để bạn tự kiểm.\n- **Mọi dòng** / **Bảng đầy đủ**: xem và sửa mọi dòng của một bài.\n- **Gom biến**: xác nhận biến thuộc khái niệm (construct) nào. Biến chưa xác nhận vẫn được tính tạm (🕓).\n- Sửa X, Y, kết quả, vai trò ngay trên thẻ (✏️ Sửa dòng này).",
    "**2. Fix flags** shows only what needs your decision.\n\n- **⚑ To check**: rows whose quote was not found in the PDF, whose page was corrected with a low match, or summary sentences without a table value. Every other row is approved automatically (🤖).\n- **🎲 Spot-check**: 5 auto-approved rows for your own check.\n- **All rows** / **Full table**: see and edit every row of a paper.\n- **Group variables**: confirm which construct each variable belongs to. Unconfirmed variables still count provisionally (🕓).\n- Edit X, Y, result and role right on the card (✏️ Edit this row).",
    "**2. 修正待查** 只列出需要您決定的項目。\n\n- **⚑ 待查**：引文未在 PDF 中找到、頁碼被更正且吻合度低，或缺少表格數值的摘要句。其他資料列自動核准（🤖）。\n- **🎲 隨機抽查**：抽出 5 列自動核准的資料列供您自行檢查。\n- **全部資料列** / **完整表格**：查看並編輯一篇論文的所有資料列。\n- **歸併變數**：確認每個變數屬於哪個構念。未確認的變數仍暫時計入（🕓）。\n- 直接在卡片上編輯 X、Y、結果與角色（✏️ 編輯此列）。")
# ---------------------------------------------------------------- redesign batch 2 (steps 4-6: FB-55, FB-12)
add("ev_view_table", "Bảng nghiên cứu", "Study table", "研究總表")
add("stt_intro",
    "{n} bài đã phân tích, mỗi bài một dòng. Cột Tiền tố → Tóm tắt kết quả được Python tính lại từ các đường dẫn của bài; muốn sửa, sửa dòng ở màn 2. [M→O] = khái niệm vừa là trung gian vừa là kết quả.",
    "{n} analyzed papers, one row each. The columns Antecedents → Results summary are rebuilt by Python from the paper's paths; to change them, edit the rows on screen 2. [M→O] = a construct that is both mediator and outcome.",
    "已分析 {n} 篇論文，每篇一列。「前因」到「結果摘要」各欄由 Python 依論文的路徑重新計算；如需修改，請在第 2 畫面編輯資料列。[M→O] = 同時為中介與結果的構念。")
add("stt_old_prompt",
    "{n} bài được phân tích bằng prompt cũ: Trọng tâm nghiên cứu và Hồ sơ mẫu còn trống cho đến khi phân tích lại (prompt v5.2).",
    "{n} papers were analyzed with an older prompt: research focus and sample profile stay empty until they are analyzed again (prompt v5.2).",
    "{n} 篇論文以舊版 prompt 分析：研究焦點與樣本描述在重新分析（prompt v5.2）前保持空白。")
add("stt_empty", "Chưa có bài nào được phân tích. Phân tích bài ở màn 1 để bảng tự điền.",
    "No paper is analyzed yet. Analyze papers on screen 1 and the table fills itself.",
    "尚未分析任何論文。請在第 1 畫面分析論文，表格會自動填入。")
add("stt_select_hint", "Chọn một dòng (ô ở mép trái) để xem các đường dẫn của bài đó và mở PDF.",
    "Select a row (box at the left edge) to see that paper's paths and open the PDF.",
    "選取一列（左側方框）即可查看該論文的路徑並開啟 PDF。")
add("stt_group_theme", "Nhóm theo chủ đề", "Group by theme", "依主題分組")
add("stt_group_theme_help", "Mỗi chủ đề một khung. Chủ đề do bạn gắn cho từng bài (chọn một dòng ở chế độ bảng phẳng).",
    "One box per theme. You tag each paper's theme (select a row in the flat table).",
    "每個主題一個區塊。主題由您為每篇論文標記（在平面表格中選取一列）。")
add("stt_group_hint", "Tắt “Nhóm theo chủ đề” để chọn một bài và sửa chủ đề của nó.",
    "Turn off “Group by theme” to select a paper and edit its theme.",
    "關閉「依主題分組」即可選取論文並編輯其主題。")
add("stt_theme_none", "Chưa gắn chủ đề", "No theme yet", "尚未標記主題")
add("stt_xlsx", "Excel (2 sheet)", "Excel (2 sheets)", "Excel（2 個工作表）")
add("stt_bib", "Tệp .bib", ".bib file", ".bib 檔")
add("stt_paths_title", "Đường dẫn của {ck} ({n})", "Paths of {ck} ({n})", "{ck} 的路徑（{n}）")
add("stt_no_paths", "Bài này chưa có đường dẫn nào được dùng.", "This paper has no path in use yet.",
    "這篇論文尚無使用中的路徑。")
add("stt_theme_label", "Chủ đề của bài", "Theme of this paper", "本篇論文的主題")
add("stt_theme_help", "Nhãn tự do do bạn đặt (ví dụ: Niềm tin vào AI). Gom chủ đề bằng AI là bước 9.",
    "A free label you choose (e.g. Trust in AI). AI theme clustering comes in step 9.",
    "由您自訂的標籤（例如：對 AI 的信任）。以 AI 歸納主題是第 9 步。")
add("stt_theme_save", "Lưu chủ đề", "Save theme", "儲存主題")
add("stt_theme_saved", "Đã lưu chủ đề.", "Theme saved.", "已儲存主題。")
add("stt_result", "Kết quả", "Result", "結果")
add("stt_page", "Trang PDF", "PDF page", "PDF 頁碼")
add("stt_pg", "trang", "page", "頁")
for _k, _vi, _en, _zh in (
        ("study_id", "Mã bài", "Study ID", "研究代碼"),
        ("citation_and_journal", "Trích dẫn & tạp chí", "Citation & journal", "引用與期刊"),
        ("theories_used", "Lý thuyết", "Theories", "理論"),
        ("research_focus", "Trọng tâm nghiên cứu", "Research focus", "研究焦點"),
        ("antecedents", "Tiền tố", "Antecedents", "前因"),
        ("mediators", "Trung gian", "Mediators", "中介"),
        ("moderators", "Điều tiết", "Moderators", "調節"),
        ("outcomes", "Kết quả (biến phụ thuộc)", "Outcomes", "結果變數"),
        ("results_summary", "Tóm tắt kết quả", "Results summary", "結果摘要"),
        ("research_design", "Thiết kế nghiên cứu", "Research design", "研究設計"),
        ("analytic_method", "Phương pháp phân tích", "Analytic method", "分析方法"),
        ("sample_n_and_profile", "Mẫu (N, hồ sơ)", "Sample (N, profile)", "樣本（N、描述）"),
        ("context_geo_and_setting", "Bối cảnh (quốc gia, lĩnh vực)", "Context (country, setting)", "情境（國家、場域）"),
        ("author_gaps", "Khoảng trống tác giả nêu", "Author-stated gaps", "作者陳述的缺口"),
        ("theme", "Chủ đề", "Theme", "主題"),
        ("hypothesis", "Giả thuyết", "Hypothesis", "假設"),
        ("role", "Vai trò", "Role", "角色"),
        ("x", "X", "X", "X"),
        ("mediator", "Trung gian (M)", "Mediator (M)", "中介（M）"),
        ("moderator", "Điều tiết (W)", "Moderator (W)", "調節（W）"),
        ("y", "Y", "Y", "Y"),
        ("effect_size", "Hệ số / thống kê", "Effect size", "效果量"),
        ("raw_iv", "IV (như trong bài)", "IV (as in paper)", "IV（論文原文）"),
        ("raw_dv", "DV (như trong bài)", "DV (as in paper)", "DV（論文原文）"),
        ("quote", "Câu trích", "Quote", "引文"),
        ("quote_check", "Kiểm tra trích dẫn", "Quote check", "引文檢查"),
        ("review", "Duyệt", "Review", "審核"),
        ("sheet_studies", "Bảng nghiên cứu", "Study table", "研究總表"),
        ("sheet_paths", "Đường dẫn", "Paths", "路徑"),
        ("res_direct", "Trực tiếp: {sig}/{n} có ý nghĩa (+{pos} / −{neg})", "Direct: {sig}/{n} significant (+{pos} / −{neg})",
         "直接：{sig}/{n} 顯著（+{pos} / −{neg}）"),
        ("res_ns", "không ý nghĩa: {paths}", "n.s.: {paths}", "不顯著：{paths}"),
        ("res_mediation", "Trung gian: {sig}/{n} có ý nghĩa", "Mediation: {sig}/{n} significant", "中介：{sig}/{n} 顯著"),
        ("res_moderation", "Điều tiết: {sig}/{n} có ý nghĩa", "Moderation: {sig}/{n} significant", "調節：{sig}/{n} 顯著"),
        ("res_none", "Không có đường dẫn được kiểm định", "No tested path", "無檢定路徑"),
        ("sign_pos", "+", "+", "+"), ("sign_neg", "−", "−", "−"), ("sign_0", "không ý nghĩa", "n.s.", "不顯著"),
        ("sign_nl", "phi tuyến / khác biệt nhóm", "nonlinear / group difference", "非線性／組間差異"),
        ("role_direct", "trực tiếp", "direct", "直接"), ("role_mediation", "trung gian", "mediation", "中介"),
        ("role_moderation", "điều tiết", "moderation", "調節"),
        ("review_auto", "duyệt tự động", "auto-approved", "自動核准"), ("review_user", "đã duyệt", "approved", "已核准"),
        ("review_pending", "cần xem", "to check", "待查"),
        ("et_al", "và cs.", "et al.", "等"), ("nd", "k.n.", "n.d.", "無日期"),
        ("design_SURVEY_SEM", "Khảo sát, SEM", "Survey, SEM", "問卷調查，SEM"),
        ("design_SURVEY_REGRESSION", "Khảo sát, hồi quy", "Survey, regression", "問卷調查，迴歸"),
        ("design_EXPERIMENT", "Thực nghiệm", "Experiment", "實驗"),
        ("design_ARCHIVAL_ECONOMETRIC", "Dữ liệu thứ cấp / kinh tế lượng", "Archival / econometric", "次級資料／計量"),
        ("design_CONFIGURATIONAL_QCA_NCA", "Cấu hình (QCA / NCA)", "Configurational (QCA / NCA)", "組態（QCA / NCA）"),
        ("design_META_ANALYSIS", "Phân tích tổng hợp", "Meta-analysis", "後設分析"),
        ("design_QUALITATIVE_PROPOSITION", "Định tính / khái niệm", "Qualitative / conceptual", "質性／概念性")):
    add("stt_" + _k, _vi, _en, _zh)

# step 6 (FB-12): roles & aliases view of screen 2, native / family level of the map
add("fix_view_roles", "Vai trò & bí danh", "Roles & aliases", "角色與別名")
add("rl_intro",
    "Mỗi khái niệm có một vai trò do quy tắc 3 tầng tính ra; bạn có thể đổi ở cột “Vai trò dùng”. Lựa chọn của bạn được dùng trong bảng nghiên cứu và bảng TCCM. ≈ = bí danh khác lý thuyết (ví dụ Effort Expectancy ≈ Perceived Ease of Use): app không bao giờ tự gộp, bạn quyết định.",
    "Each construct gets a role from the three-tier rule; you can change it in the “Role used” column. Your choice is used in the study table and the TCCM table. ≈ = a cross-theory alias (e.g. Effort Expectancy ≈ Perceived Ease of Use): the app never merges them, you decide.",
    "每個構念依三層規則取得一個角色；您可在「使用的角色」欄修改。您的選擇會用於研究總表與 TCCM 表。≈ = 跨理論別名（例如 Effort Expectancy ≈ Perceived Ease of Use）：應用程式從不自動合併，由您決定。")
add("rl_none", "Chưa có khái niệm nào: phân tích bài trước.", "No construct yet: analyze papers first.",
    "尚無構念：請先分析論文。")
add("rl_alias_warning",
    "Thư viện có cả hai phía của bí danh khác lý thuyết: {pairs}. Chúng được giữ riêng; nếu muốn so sánh chung, hãy gom chúng vào một nhóm khái niệm (Gom biến › Nhóm).",
    "Your library holds both sides of cross-theory aliases: {pairs}. They are kept apart; to compare them together, put them in one construct family (Group variables › Families).",
    "您的文獻庫同時包含跨理論別名的兩端：{pairs}。它們保持分開；若要一起比較，請將它們放入同一構念家族（歸併變數 › 家族）。")
add("rl_alias_badge", "≈ {partner}", "≈ {partner}", "≈ {partner}")
add("rl_alias_in_lib", "cũng có trong thư viện", "also in your library", "也在文獻庫中")
add("rl_col_name", "Khái niệm", "Construct", "構念")
add("rl_col_auto", "Vai trò theo quy tắc", "Rule role", "規則角色")
add("rl_col_auto_help", "Vai trò do quy tắc 3 tầng [M→O] tính từ mọi đường dẫn của thư viện.",
    "The role the three-tier [M→O] rule gives from every path of the library.",
    "由三層 [M→O] 規則依文獻庫所有路徑計算的角色。")
add("rl_col_role", "Vai trò dùng", "Role used", "使用的角色")
add("rl_col_role_help", "“Theo quy tắc” = dùng vai trò tự động. Chọn vai trò khác để ghi đè.",
    "“By rule” = use the automatic role. Pick another role to override it.",
    "「依規則」= 使用自動角色。選擇其他角色即可覆寫。")
add("rl_col_papers", "Số bài", "Papers", "論文數")
add("rl_col_alias", "Bí danh khác lý thuyết", "Cross-theory alias", "跨理論別名")
add("rl_col_alias_help", "Cùng ý tưởng nhưng tên trong lý thuyết khác. Chỉ là nhắc nhở, không bao giờ tự gộp.",
    "The same idea named by another theory. A reminder only, never merged automatically.",
    "同一概念在另一理論中的名稱。僅為提醒，從不自動合併。")
for _k, _vi, _en, _zh in (("auto", "Theo quy tắc", "By rule", "依規則"), ("antecedent", "Tiền tố", "Antecedent", "前因"),
                          ("mediator", "Trung gian", "Mediator", "中介"), ("moderator", "Điều tiết", "Moderator", "調節"),
                          ("outcome", "Kết quả", "Outcome", "結果"),
                          ("mediator_outcome", "Trung gian + kết quả [M→O]", "Mediator + outcome [M→O]", "中介＋結果 [M→O]"),
                          ("trait", "Đặc điểm cá nhân", "Trait", "個人特質")):
    add("rl_r_" + _k, _vi, _en, _zh)
add("rl_save", "Lưu {n} thay đổi", "Save {n} changes", "儲存 {n} 項變更")
add("rl_saved", "Đã lưu {n} vai trò.", "Saved {n} roles.", "已儲存 {n} 個角色。")
add("rl_mo_caveat",
    "Lưu ý: danh sách từ của quy tắc [M→O] được rút ra từ bảng 2.1 của luận án, nên mức cải thiện đo trên chính bảng đó là lạc quan.",
    "Note: the word lists of the [M→O] rule were derived from thesis Table 2.1, so the gain measured on that same table is optimistic.",
    "注意：[M→O] 規則的詞表取自論文表 2.1，因此在同一張表上量得的改善偏樂觀。")
add("gp_level", "Cấp khái niệm", "Construct level", "構念層級")
add("gp_level_native", "Khái niệm gốc", "Native", "原始構念")
add("gp_level_family", "Nhóm khái niệm", "Family", "構念家族")
add("gp_level_help",
    "Khái niệm gốc: mỗi khái niệm giữ tên riêng (bí danh khác lý thuyết không gộp). Nhóm: các khái niệm thuộc cùng một nhóm đã xác nhận được đếm chung.",
    "Native: every construct keeps its own name (cross-theory aliases stay apart). Family: constructs of the same confirmed family are counted together.",
    "原始構念：每個構念保留自己的名稱（跨理論別名不合併）。家族：同一已確認家族的構念合併計算。")
add("gp_level_no_family", "Chưa có nhóm khái niệm nào được xác nhận, nên bản đồ vẫn dùng khái niệm gốc.",
    "No construct family is confirmed yet, so the map still shows native constructs.",
    "尚未確認任何構念家族，因此地圖仍顯示原始構念。")
add("gp_alias_native", "≈ Bí danh khác lý thuyết được giữ riêng trên bản đồ: {pairs}.",
    "≈ Cross-theory aliases kept apart on the map: {pairs}.", "≈ 地圖上保持分開的跨理論別名：{pairs}。")
add("gp_alias_family", "≈ Nhóm “{fam}” gộp bí danh khác lý thuyết ({pairs}): số đếm của nhóm này dựa trên liên kết bí danh đó.",
    "≈ Family “{fam}” groups cross-theory aliases ({pairs}): its counts rest on that alias link.",
    "≈ 家族「{fam}」包含跨理論別名（{pairs}）：其計數依賴該別名連結。")
add("help_page_evidence",
    "**3. Bảng nghiên cứu & gap**: Python lập bảng và tìm khoảng trống (không dùng AI).\n\n- **Bảng nghiên cứu**: 15 cột, mỗi bài một dòng; chọn một dòng để xem đường dẫn và mở PDF; tải Excel (bảng + đường dẫn) và .bib.\n- **Bản đồ** (khái niệm gốc hoặc nhóm), **Khoảng trống** (ứng viên + chat với agent, bạn duyệt từng thẻ), **Bảng TCCM**.\n- Dòng “Thư viện hiện đủ cho” cho biết loại gap nào đáng tin với số bài hiện có.",
    "**3. Study table & gaps**: Python builds the table and finds gaps (no AI).\n\n- **Study table**: 15 columns, one row per paper; select a row to see its paths and open the PDF; download Excel (table + paths) and .bib.\n- **Map** (native constructs or families), **Gaps** (candidates + the agent chat, you approve each card), **TCCM table**.\n- The “Your library supports now” line says which gap kinds are trustworthy with the papers you have.",
    "**3. 研究總表與缺口**：由 Python 建表並找出缺口（不用 AI）。\n\n- **研究總表**：15 欄，每篇論文一列；選取一列可查看路徑並開啟 PDF；可下載 Excel（總表＋路徑）與 .bib。\n- **地圖**（原始構念或家族）、**缺口**（候選＋代理對話，由您逐一核准）、**TCCM 表**。\n- 「文獻庫目前足以支援」一行說明以現有論文數，哪些缺口類型可信。")
