"""UI text of the pending-features batch (2026-12-04, spec docs/specs/archive/pending-features.md): PRISMA 2020 diagram
(FB-71), reading streak (FB-64), Markdown / Obsidian export (FB-65), new papers since the last search (FB-66),
advisor meeting .ics (FB-67), Zotero import (FB-72) and push (FB-68), privacy notice (FB-48).
Same keys in the 3 languages, same str.format params. Merged into V2_TEXT by ui/v2/i18n.py.
"""

from __future__ import annotations

from ui.v2.i18n_scout import EN, VI, ZH

PENDING_TEXT = {VI: {}, EN: {}, ZH: {}}


def add(key: str, vi: str, en: str, zh: str) -> None:
    PENDING_TEXT[VI][key], PENDING_TEXT[EN][key], PENDING_TEXT[ZH][key] = vi, en, zh


# ---------------------------------------------------------------- FB-64 reading progress (sidebar)
# browser walk 04/12: "read" alone clashed with the "Read by AI" stat card, so the line names both counts.
# Design review 05/12: the streak was cut (PhD reading is bursty); the line keeps x/N read + a thin bar.
add("pf_read_line", "📖 Bạn đã đọc {read}/{total} · AI đã đọc {ai}", "📖 You read {read}/{total} · AI read {ai}",
    "📖 你已讀 {read}/{total} · AI 已讀 {ai}")
add("pf_read_help", "\"Bạn đã đọc\" = bài bạn đánh dấu Đã đọc trong Thư viện. \"AI đã đọc\" = bài đã được AI trích các mục "
    "(cùng số với thẻ \"Đã đọc bằng AI\").",
    "\"You read\" = papers you marked Read in Library. \"AI read\" = papers whose fields the AI extracted (the same "
    "number as the \"Read by AI\" card).",
    "「你已讀」= 你在文獻庫標為「已讀」的論文。「AI 已讀」= AI 已擷取欄位的論文（與「已由 AI 閱讀」卡片的數字相同）。")

# ---------------------------------------------------------------- FB-71 PRISMA 2020 diagram (Screen 3 + packet)
add("pf_prisma_title", "Sơ đồ PRISMA 2020", "PRISMA 2020 flow diagram", "PRISMA 2020 流程圖")
add("pf_prisma_help",
    "Vẽ từ nhật ký tìm kiếm: OpenAlex = cơ sở dữ liệu; mở rộng trích dẫn, Zotero và bài thêm tay = phương pháp khác. \"Loại bởi công cụ tự động\" = lọc theo hạng tạp chí và cắt theo điểm xếp hạng. \"Đánh giá toàn văn\" = bài có PDF, \"đưa vào\" = bài đã đọc.",
    "Built from the search log: OpenAlex = database; citation expansion, Zotero, and manual additions = other methods. \"Marked as ineligible by automation tools\" = journal-tier filtering and ranking cutoff. \"Assessed for eligibility\" = papers with PDF; \"included\" = papers read.",
    "依搜尋紀錄自動繪製：OpenAlex = 資料庫；引文拓展、Zotero 與手動新增 = 其他方法。「由自動化工具排除」= 期刊等級篩選與排序截斷。「全文資格評估」= 已有 PDF 的論文；「納入」= 已閱讀論文。")
add("pf_prisma_bad", "Các con số chưa khớp nhau nên chưa vẽ sơ đồ. Hãy hoàn tất một lượt tìm kiếm rồi thử lại.",
    "The counts do not reconcile yet, so the diagram cannot be drawn. Complete a search run and try again.",
    "各階段數字尚未對齊，暫無法繪製流程圖。請完成一輪搜尋後再試。")
add("pf_prisma_empty", "Chưa có lượt tìm kiếm nào hoàn tất.", "No completed searches yet.", "尚無已完成的搜尋。")
add("pf_prisma_dl", "Tải sơ đồ (.svg)", "Download diagram (.svg)", "下載流程圖（.svg）")
add("pf_prisma_expand", "Phóng to", "Zoom in", "放大檢視")
add("pf_prisma_alt", "Sơ đồ PRISMA 2020 của các lượt tìm kiếm", "PRISMA 2020 flow diagram of search runs",
    "搜尋歷程之 PRISMA 2020 流程圖")
# the boxes of the official template (keys of core/screening.py LABELS, prefixed pf_pr_)
for _k, _vi, _en, _zh in (
        ("title", "Sơ đồ PRISMA 2020", "PRISMA 2020 flow diagram", "PRISMA 2020 流程圖"),
        ("col_databases", "Tìm nghiên cứu qua cơ sở dữ liệu và registry", "Identification of studies via databases and registers",
         "透過資料庫與登錄平台識別研究"),
        ("col_other", "Tìm nghiên cứu qua phương pháp khác", "Identification of studies via other methods", "透過其他方法識別研究"),
        ("stage_identification", "Nhận diện", "Identification", "識別"),
        ("stage_screening", "Sàng lọc", "Screening", "篩選"),
        ("stage_included", "Đưa vào", "Included", "納入"),
        ("identified_from", "Bản ghi tìm được từ:", "Records identified from:", "識別紀錄來源："),
        ("databases", "Cơ sở dữ liệu", "Databases", "資料庫"),
        ("registers", "Registry", "Registers", "登錄平台"),
        ("removed_before", "Bản ghi loại trước khi sàng lọc:", "Records removed before screening:", "篩選前移除之紀錄："),
        ("removed_duplicates", "Bản ghi trùng bị loại", "Duplicate records removed", "移除重複紀錄"),
        ("removed_automation", "Loại bởi công cụ tự động", "Records marked as ineligible by automation tools",
         "由自動化工具排除之紀錄"),
        ("removed_other", "Loại vì lý do khác", "Records removed for other reasons", "因其他原因移除之紀錄"),
        ("records_screened", "Bản ghi được sàng lọc", "Records screened", "已篩選紀錄"),
        ("records_excluded", "Bản ghi bị loại", "Records excluded", "排除之紀錄"),
        ("sought", "Bài cần lấy toàn văn", "Reports sought for retrieval", "嘗試取得全文之報告"),
        ("not_retrieved", "Bài không lấy được", "Reports not retrieved", "未取得全文之報告"),
        ("assessed", "Bài được đánh giá toàn văn", "Reports assessed for eligibility", "進行全文資格評估之報告"),
        ("reports_excluded", "Bài bị loại:", "Reports excluded:", "排除之報告："),
        ("studies_included", "Nghiên cứu đưa vào tổng quan", "Studies included in review", "納入文獻回顧之研究"),
        ("reports_included", "Bài của các nghiên cứu được đưa vào", "Reports of included studies", "納入研究之報告"),
        ("not_sought", "Không lấy sau khi xem tiêu đề / tóm tắt", "Not sought after title/abstract screening",
         "經標題／摘要篩選後未取全文"),
        ("pending", "Chưa sàng lọc xong: {n} bản ghi còn chờ quyết định (chưa có PDF hoặc chưa đọc)",
         "Screening incomplete: {n} records still pending a decision (no PDF or unread)",
         "篩選尚未完成：仍有 {n} 筆紀錄待決定（尚無 PDF 或未閱讀）"),
        ("n", "(n = {n})", "(n = {n})", "(n = {n})"),
        ("src_openalex", "OpenAlex", "OpenAlex", "OpenAlex"),
        ("src_citation_searching", "Tìm theo trích dẫn", "Citation searching", "引文追蹤"),
        ("src_zotero", "Zotero", "Zotero", "Zotero"),
        ("src_manual", "Thêm tay", "Added manually", "手動新增"),
        ("source", "Theo: Page MJ, et al. The PRISMA 2020 statement. BMJ 2021;372:n71",
         "Source: Page MJ, et al. The PRISMA 2020 statement. BMJ 2021;372:n71",
         "出處：Page MJ, et al. The PRISMA 2020 statement. BMJ 2021;372:n71")):
    add("pf_pr_" + _k, _vi, _en, _zh)

# ---------------------------------------------------------------- Screen 3 export bar (design review 05/12)
# file downloads stay together ("Other files" popover); the .ics form and the Zotero write open their own dialog
add("pf_other_files", "Tệp khác", "Other files", "其他檔案")
add("pf_other_files_help", "BibTeX và ghi chú Markdown: bấm là tải.", "BibTeX and Markdown notes: one click downloads.",
    "BibTeX 與 Markdown 筆記：按一下即下載。")
add("pf_ics_btn", "Lịch họp (.ics)", "Meeting (.ics)", "會議行事曆（.ics）")
add("pf_zp_btn", "Gửi sang Zotero", "Send to Zotero", "匯出至 Zotero")
add("pf_md_dl", "Ghi chú Markdown (Obsidian, .zip)", "Markdown notes (Obsidian, .zip)", "Markdown 筆記（Obsidian，.zip）")
add("pf_md_help", "Mỗi bài một file .md (YAML, trích dẫn có số trang), một file Gap cards với [[liên kết]] tới từng bài, và Index.md.",
    "One .md file per paper (YAML front matter, page-cited quotes), a Gap cards file with [[links]] to each paper, and Index.md.",
    "每篇論文一個 .md 檔（含 YAML 標頭與附頁碼引文）、一份以 [[連結]] 串接各篇論文的缺口卡檔案，以及 Index.md。")
add("pf_ics_title", "Lịch họp với thầy/cô (.ics)", "Advisor meeting (.ics)", "指導教授會議（.ics）")
add("pf_ics_help", "Mở file bằng Outlook, Google Calendar hoặc Apple Calendar. Nội dung: các bài chính kèm RQ và các thẻ gap.",
    "Open with Outlook, Google Calendar, or Apple Calendar. Includes your key papers with RQs and gap cards.",
    "可使用 Outlook、Google 日曆或 Apple 行事曆開啟。議程包含關鍵論文、研究問題（RQ）與缺口卡。")
add("pf_ics_date", "Ngày", "Date", "日期")
add("pf_ics_time", "Giờ", "Time", "時間")
add("pf_ics_len", "Thời lượng", "Duration", "時長")
add("pf_ics_min", "{n} phút", "{n} min", "{n} 分鐘")
add("pf_ics_title_field", "Tiêu đề", "Title", "標題")
add("pf_ics_default_title", "Họp với thầy/cô: tổng quan tài liệu", "Advisor meeting: literature review", "指導教授會議：文獻回顧")
add("pf_ics_dl", "Tải lịch họp (.ics)", "Download meeting (.ics)", "下載會議邀請（.ics）")

# ---------------------------------------------------------------- FB-68 Zotero push (Screen 3)
add("pf_zp_title", "Gửi sang Zotero", "Send to Zotero", "匯出至 Zotero")
add("pf_zp_no_key", "Chưa có Zotero user ID và API key. Thêm ở Cài đặt › API & model.",
    "No Zotero user ID or API key yet. Add them in Settings › API & models.",
    "尚未設定 Zotero 使用者 ID 與 API key。請至「設定 › API 與模型」新增。")
add("pf_zp_none", "Mọi bài trong danh sách đã được gửi rồi.", "All shortlisted papers have already been sent.",
    "候選清單中的所有論文皆已傳送。")
add("pf_zp_send", "Gửi {n} bài sang Zotero", "Send {n} papers to Zotero", "傳送 {n} 篇論文至 Zotero")
add("pf_zp_confirm", "Thao tác này ghi vào thư viện Zotero online của bạn: {n} bài (kèm ghi chú). Tiếp tục?",
    "This will write {n} papers (with notes) to your online Zotero library. Continue?",
    "這會將 {n} 篇論文（含筆記）寫入您的線上 Zotero 文獻庫。確定繼續嗎？")
add("pf_zp_yes", "Có, gửi đi", "Yes, send", "確定傳送")
add("pf_zp_cancel", "Hủy", "Cancel", "取消")
add("pf_zp_done", "Đã gửi {sent} bài sang Zotero ({failed} lỗi).", "Sent {sent} papers to Zotero ({failed} failed).",
    "已傳送 {sent} 篇論文至 Zotero（{failed} 篇失敗）。")
add("pf_zp_err_zp_forbidden", "Zotero từ chối (403): API key chưa có quyền ghi, hoặc user ID sai.",
    "Zotero rejected (403): API key lacks write permission, or user ID is incorrect.",
    "Zotero 拒絕存取（403）：API key 缺少寫入權限，或使用者 ID 有誤。")
add("pf_zp_err_zp_rate_limited", "Zotero đang giới hạn tốc độ. Thử lại sau ít phút.",
    "Zotero is rate-limiting requests. Try again in a few minutes.", "Zotero 正在限制請求頻率，請數分鐘後再試。")
add("pf_zp_err_zp_network", "Không kết nối được api.zotero.org.", "Could not connect to api.zotero.org.", "無法連線至 api.zotero.org。")
add("pf_zp_err_zp_http", "Zotero trả lỗi HTTP {status}.", "Zotero returned HTTP error {status}.", "Zotero 回傳 HTTP 錯誤 {status}。")
add("pf_zp_err_zp_no_user", "User ID của Zotero phải là một dãy số.", "Zotero user ID must be a numeric string.",
    "Zotero 使用者 ID 必須為純數字。")
add("pf_zp_note_title", "Ghi chú từ Research EZ", "Notes from Research EZ", "來自 Research EZ 的筆記")

# ---------------------------------------------------------------- Settings: Zotero keys + privacy (FB-68, FB-48)
add("pf_set_zot_title", "Zotero (không bắt buộc)", "Zotero (optional)", "Zotero（選用）")
add("pf_set_zot_body",
    "Để **gửi** bài sang thư viện Zotero online: tạo API key có quyền ghi tại [zotero.org/settings/keys]"
    "(https://www.zotero.org/settings/keys); user ID là con số ghi trên trang đó. Để **nhập** một collection thì không "
    "cần key: chỉ cần Zotero 7 đang mở.",
    "To **send** papers to your online Zotero library: create an API key with write access at [zotero.org/settings/keys](https://www.zotero.org/settings/keys); your user ID is shown on that page. To **import** a collection, no key is needed—just keep Zotero 7 open.",
    "若要將論文**傳送**至線上 Zotero 文獻庫：請於 [zotero.org/settings/keys](https://www.zotero.org/settings/keys) 建立具寫入權限的 API key，該頁亦顯示您的使用者 ID。若只需**匯入**收藏，則不需金鑰，保持 Zotero 7 開啟即可。")
add("pf_set_zot_user", "Zotero user ID", "Zotero user ID", "Zotero 使用者 ID")
add("pf_set_zot_key", "Zotero API key", "Zotero API key", "Zotero API key")
add("pf_set_zot_save", "Lưu Zotero", "Save Zotero", "儲存 Zotero 設定")
add("pf_set_zot_saved", "Đã lưu vào .env trên máy này.", "Saved to .env on this computer.", "已儲存至本機的 .env 檔案。")
add("pf_set_zot_have", "Đã có API key cho user {user}.", "API key saved for user {user}.", "已為使用者 {user} 儲存 API key。")
add("pf_set_zot_bad", "User ID phải là số và API key không được để trống.", "User ID must be numeric and API key cannot be empty.",
    "使用者 ID 必須為數字，且 API key 不可留空。")
add("pf_privacy",
    "🔒 Quyền riêng tư: chỉ văn bản bạn gửi cho nhóm trợ lý ở Bước 1 (ý tưởng, tóm tắt cần dịch/tóm tắt) được gửi tới nhà cung cấp AI bạn chọn. API key, thư viện và PDF luôn ở lại máy bạn.",
    "🔒 Privacy: only text you send to the assistant team in Step 1 (ideas and abstracts to translate or summarize) is sent to your chosen AI provider. API keys, your library, and PDFs always stay on your computer.",
    "🔒 隱私說明：僅您在步驟 1 傳送給助理團隊的文字（構想與需翻譯／摘要的摘要內容）會送至所選 AI 供應商。API key、文獻庫與 PDF 始終留在您的電腦上。")

# ---------------------------------------------------------------- FB-66 new papers since the last search (Screen 1)
add("pf_new_title", "Bài mới từ lần tìm trước", "New papers since last search", "自上次搜尋後的新論文")
add("pf_new_help",
    "Chạy lại các truy vấn của một lượt tìm đã lưu, chỉ lấy bài **xuất bản từ ngày đó trở đi** (ngày do nhà xuất bản ghi), "
    "cùng khoảng năm và hạng tạp chí; bỏ qua bài đã có trong danh sách. Chi phí như một lượt tìm.",
    "Re-runs the queries from a saved search, keeping only papers **published on or after that date** (publisher date) with the same year range and journal tier; skips papers already in your shortlist. Uses the same quota as one search.",
    "重新執行已儲存搜尋的查詢，僅擷取**該日（含）以後出版**（依出版社日期）且符合相同年份與期刊等級的論文，並略過已在候選清單中的文章。額度消耗與一次搜尋相同。")
add("pf_new_btn", "Kiểm tra bài mới", "Check for new papers", "檢查新論文")
add("pf_new_running", "Đang kiểm tra… kết quả hiện ở đây khi xong.", "Checking… results will appear here when ready.",
    "正在檢查…完成後結果將顯示於此。")
add("pf_new_pick", "Lượt tìm đã lưu", "Saved search", "已儲存的搜尋")
add("pf_new_run", "{topic} · {date}", "{topic} · {date}", "{topic} · {date}")
add("pf_new_since", "Từ ngày", "Since", "起始日期")
add("pf_new_check", "Kiểm tra ngay", "Check now", "立即檢查")
add("pf_new_none", "Không có bài mới nào xuất bản từ {since} đạt hạng đã chọn.",
    "No new papers published since {since} at the selected tier.", "自 {since} 以來沒有符合所選等級的新論文。")
add("pf_new_found_n", "{n} bài mới từ {since}. Chọn dòng để giữ, rồi bấm Lưu.",
    "{n} new papers since {since}. Select rows to keep, then click Save.", "自 {since} 起找到 {n} 篇新論文。勾選要保留的列後點擊儲存。")
add("pf_new_save", "Lưu {n} bài vào danh sách", "Save {n} papers to shortlist", "儲存 {n} 篇至候選清單")
add("pf_new_saved", "Đã thêm {n} bài vào danh sách.", "Added {n} papers to shortlist.", "已加入 {n} 篇論文至候選清單。")
add("ev_pf_new_found", "Tìm thấy {n} bài mới từ {since}", "Found {n} new papers since {since}", "自 {since} 以來找到 {n} 篇新論文")
add("bg_kind_newcheck", "Kiểm tra bài mới", "New-paper check", "新論文檢查")

# ---------------------------------------------------------------- FB-72 Zotero import (Screen 1)
add("pf_zi_title", "Nhập từ Zotero", "Import from Zotero", "從 Zotero 匯入")
add("pf_zi_help",
    "Chỉ đọc: thêm bài của một collection Zotero vào Thư viện (Chưa xếp dự án). Cần Zotero 7 đang mở (Cài đặt › Nâng cao: cho phép ứng dụng khác trên máy này kết nối); nếu không, app đọc một **bản sao** của zotero.sqlite. Không ghi gì vào Zotero.",
    "Read-only: imports papers from a Zotero collection into Library (Unsorted). Requires Zotero 7 open (Settings › Advanced: allow other applications on this computer to communicate with Zotero); otherwise the app reads a **copy** of zotero.sqlite. Nothing is written to Zotero.",
    "唯讀模式：將 Zotero 某個收藏中的論文匯入文獻庫（未分類）。需開啟 Zotero 7（設定 › 進階：允許本機其他應用程式與 Zotero 通訊）；否則本程式將讀取 zotero.sqlite 的**副本**，不會修改 Zotero 資料。")
add("pf_zi_connect", "Kết nối Zotero", "Connect Zotero", "連線至 Zotero")
add("pf_zi_mode_api", "Đã kết nối Zotero đang chạy (local API).", "Connected to running Zotero (local API).",
    "已連線至執行中的 Zotero（本機 API）。")
add("pf_zi_mode_snapshot", "Zotero không trả lời, đang đọc bản sao của zotero.sqlite.",
    "Zotero did not respond; reading a copy of zotero.sqlite.", "Zotero 無回應，改讀取 zotero.sqlite 副本。")
add("pf_zi_none", "Không tìm thấy Zotero: hãy mở Zotero 7 và bật \"cho phép ứng dụng khác kết nối\", rồi bấm lại.",
    "Zotero not found: open Zotero 7, enable \"allow other applications to communicate\", and try again.",
    "找不到 Zotero：請開啟 Zotero 7 並啟用「允許其他應用程式通訊」，然後再試一次。")
add("pf_zi_collection", "Collection", "Collection", "收藏（Collection）")
add("pf_zi_no_collections", "Thư viện Zotero này chưa có collection nào.", "This Zotero library has no collections yet.",
    "此 Zotero 文獻庫尚無任何收藏。")
add("pf_zi_preview", "Xem trước", "Preview", "預覽")
add("pf_zi_counts", "{new} bài mới · {known} bài đã có trong Thư viện", "{new} new · {known} already in Library",
    "{new} 篇新論文 · {known} 篇已在文獻庫")
add("pf_zi_col_status", "Trạng thái", "Status", "狀態")
add("pf_zi_status_new", "Mới", "New", "新論文")
add("pf_zi_status_known", "Đã có", "Already added", "已存在")
add("pf_zi_add", "Thêm {n} bài vào Thư viện", "Add {n} papers to Library", "加入 {n} 篇論文至文獻庫")
add("pf_zi_added", "Đã thêm {n} bài từ Zotero.", "Added {n} papers from Zotero.", "已從 Zotero 匯入 {n} 篇論文。")
add("pf_zi_enriched", "Đã khớp {n} bài với OpenAlex (hạng tạp chí, tóm tắt, PDF mở).",
    "Matched {n} papers with OpenAlex (journal tier, abstract, free PDF).", "已於 OpenAlex 比對 {n} 篇論文（期刊等級、摘要、免費 PDF）。")
add("pf_zi_error", "Không đọc được Zotero: {err}", "Could not read Zotero: {err}", "無法讀取 Zotero：{err}")
add("pf_col_title", "Tiêu đề", "Title", "篇名")
add("pf_col_year", "Năm", "Year", "年份")
add("pf_col_journal", "Tạp chí", "Journal", "期刊")
add("pf_col_tier", "Hạng", "Tier", "等級")
