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
add("pf_read_help", "\"Bạn đã đọc\" = bài bạn đánh dấu Đã đọc ở màn hình 2. \"AI đã đọc\" = bài đã được AI trích các mục "
    "(cùng số với thẻ \"Đã đọc bằng AI\").",
    "\"You read\" = papers you marked Read on Screen 2. \"AI read\" = papers whose fields the AI extracted (the same "
    "number as the \"Read by AI\" card).",
    "「你已讀」= 你在畫面 2 標為「已讀」的論文。「AI 已讀」= AI 已擷取欄位的論文（與「已由 AI 閱讀」卡片的數字相同）。")

# ---------------------------------------------------------------- FB-71 PRISMA 2020 diagram (Screen 3 + packet)
add("pf_prisma_title", "Sơ đồ PRISMA 2020", "PRISMA 2020 flow diagram", "PRISMA 2020 流程圖")
add("pf_prisma_help",
    "Vẽ từ nhật ký tìm kiếm: OpenAlex = cơ sở dữ liệu; mở rộng từ trích dẫn, Zotero và bài thêm tay = phương pháp khác. "
    "\"Loại bởi công cụ tự động\" = lọc theo hạng tạp chí và cắt theo điểm xếp hạng. \"Đánh giá toàn văn\" = bài có PDF, "
    "\"đưa vào\" = bài đã đọc.",
    "Drawn from the search log: OpenAlex = database; citation expansion, Zotero and papers added by hand = other methods. "
    "\"Marked as ineligible by automation tools\" = the journal-tier filter and the ranking cut-off. \"Assessed\" = "
    "papers with a PDF, \"included\" = papers read.",
    "依搜尋記錄繪製：OpenAlex = 資料庫；從引文拓展、Zotero 與手動加入 = 其他方法。「自動化工具判定不符」= 期刊等級篩選與排名截斷。"
    "「全文評估」= 有 PDF 的論文，「納入」= 已閱讀的論文。")
add("pf_prisma_bad", "Các con số chưa khớp nhau nên chưa vẽ sơ đồ. Hãy hoàn tất một lượt tìm kiếm rồi thử lại.",
    "The counts do not add up yet, so no diagram is drawn. Finish a search round and try again.",
    "數字尚未對齊，因此不繪製流程圖。請完成一輪搜尋後再試。")
add("pf_prisma_empty", "Chưa có lượt tìm kiếm nào hoàn tất.", "No finished search yet.", "尚無完成的搜尋。")
add("pf_prisma_dl", "Tải sơ đồ (.svg)", "Download diagram (.svg)", "下載流程圖 (.svg)")
add("pf_prisma_expand", "Phóng to", "Expand", "放大")
add("pf_prisma_alt", "Sơ đồ PRISMA 2020 của các lượt tìm kiếm", "PRISMA 2020 flow diagram of the searches",
    "搜尋的 PRISMA 2020 流程圖")
# the boxes of the official template (keys of core/screening.py LABELS, prefixed pf_pr_)
for _k, _vi, _en, _zh in (
        ("title", "Sơ đồ PRISMA 2020", "PRISMA 2020 flow diagram", "PRISMA 2020 流程圖"),
        ("col_databases", "Tìm nghiên cứu qua cơ sở dữ liệu và registry", "Identification of studies via databases and registers",
         "透過資料庫與登錄平台識別研究"),
        ("col_other", "Tìm nghiên cứu qua phương pháp khác", "Identification of studies via other methods", "透過其他方法識別研究"),
        ("stage_identification", "Nhận diện", "Identification", "識別"),
        ("stage_screening", "Sàng lọc", "Screening", "篩選"),
        ("stage_included", "Đưa vào", "Included", "納入"),
        ("identified_from", "Bản ghi tìm được từ:", "Records identified from:", "識別的紀錄來源："),
        ("databases", "Cơ sở dữ liệu", "Databases", "資料庫"),
        ("registers", "Registry", "Registers", "登錄平台"),
        ("removed_before", "Bản ghi loại trước khi sàng lọc:", "Records removed before screening:", "篩選前移除的紀錄："),
        ("removed_duplicates", "Bản ghi trùng bị loại", "Duplicate records removed", "移除重複紀錄"),
        ("removed_automation", "Loại bởi công cụ tự động", "Records marked as ineligible by automation tools",
         "自動化工具判定不符的紀錄"),
        ("removed_other", "Loại vì lý do khác", "Records removed for other reasons", "因其他原因移除的紀錄"),
        ("records_screened", "Bản ghi được sàng lọc", "Records screened", "已篩選紀錄"),
        ("records_excluded", "Bản ghi bị loại", "Records excluded", "排除的紀錄"),
        ("sought", "Bài cần lấy toàn văn", "Reports sought for retrieval", "嘗試取得全文的報告"),
        ("not_retrieved", "Bài không lấy được", "Reports not retrieved", "未取得的報告"),
        ("assessed", "Bài được đánh giá toàn văn", "Reports assessed for eligibility", "進行全文評估的報告"),
        ("reports_excluded", "Bài bị loại:", "Reports excluded:", "排除的報告："),
        ("studies_included", "Nghiên cứu đưa vào tổng quan", "Studies included in review", "納入回顧的研究"),
        ("reports_included", "Bài của các nghiên cứu được đưa vào", "Reports of included studies", "納入研究的報告"),
        ("not_sought", "Không lấy sau khi xem tiêu đề / tóm tắt", "Not sought after title/abstract screening",
         "標題／摘要篩選後未取得"),
        ("pending", "Chưa sàng lọc xong: {n} bản ghi còn chờ quyết định (chưa có PDF hoặc chưa đọc)",
         "Screening not finished: {n} records still wait for a decision (no PDF yet or not read yet)",
         "篩選尚未完成：{n} 筆紀錄仍待決定（尚無 PDF 或尚未閱讀）"),
        ("n", "(n = {n})", "(n = {n})", "(n = {n})"),
        ("src_openalex", "OpenAlex", "OpenAlex", "OpenAlex"),
        ("src_citation_searching", "Tìm theo trích dẫn", "Citation searching", "引用追蹤"),
        ("src_zotero", "Zotero", "Zotero", "Zotero"),
        ("src_manual", "Thêm tay", "Added by hand", "手動加入"),
        ("source", "Theo: Page MJ, et al. The PRISMA 2020 statement. BMJ 2021;372:n71",
         "From: Page MJ, et al. The PRISMA 2020 statement. BMJ 2021;372:n71",
         "出處：Page MJ, et al. The PRISMA 2020 statement. BMJ 2021;372:n71")):
    add("pf_pr_" + _k, _vi, _en, _zh)

# ---------------------------------------------------------------- Screen 3 export bar (design review 05/12)
# file downloads stay together ("Other files" popover); the .ics form and the Zotero write open their own dialog
add("pf_other_files", "Tệp khác", "Other files", "其他檔案")
add("pf_other_files_help", "BibTeX và ghi chú Markdown: bấm là tải.", "BibTeX and Markdown notes: one click downloads.",
    "BibTeX 與 Markdown 筆記：按一下即下載。")
add("pf_ics_btn", "Lịch họp (.ics)", "Meeting (.ics)", "會議（.ics）")
add("pf_zp_btn", "Gửi sang Zotero", "Send to Zotero", "送到 Zotero")
add("pf_md_dl", "Ghi chú Markdown (Obsidian, .zip)", "Markdown notes (Obsidian, .zip)", "Markdown 筆記（Obsidian，.zip）")
add("pf_md_help", "Mỗi bài một file .md (YAML, trích dẫn có số trang), một file Gap cards với [[liên kết]] tới từng bài, và Index.md.",
    "One .md note per paper (YAML front matter, page-cited quotes), a Gap cards note with [[links]] to each paper, and Index.md.",
    "每篇論文一個 .md 筆記（YAML 標頭、附頁碼的引文），一個以 [[連結]] 指向各論文的缺口卡筆記，以及 Index.md。")
add("pf_ics_title", "Lịch họp với thầy/cô (.ics)", "Advisor meeting (.ics)", "指導教授會議（.ics）")
add("pf_ics_help", "Mở file bằng Outlook, Google Calendar hoặc Apple Calendar. Nội dung: các bài chính kèm RQ và các thẻ gap.",
    "Open it with Outlook, Google Calendar or Apple Calendar. Agenda: the key papers with their RQ and your gap cards.",
    "可用 Outlook、Google 日曆或 Apple 日曆開啟。議程：關鍵論文及其研究問題與你的缺口卡。")
add("pf_ics_date", "Ngày", "Date", "日期")
add("pf_ics_time", "Giờ", "Time", "時間")
add("pf_ics_len", "Thời lượng", "Length", "長度")
add("pf_ics_min", "{n} phút", "{n} min", "{n} 分鐘")
add("pf_ics_title_field", "Tiêu đề", "Title", "標題")
add("pf_ics_default_title", "Họp với thầy/cô: tổng quan tài liệu", "Advisor meeting: literature review", "指導教授會議：文獻回顧")
add("pf_ics_dl", "Tải lịch họp (.ics)", "Download invite (.ics)", "下載會議邀請（.ics）")

# ---------------------------------------------------------------- FB-68 Zotero push (Screen 3)
add("pf_zp_title", "Gửi sang Zotero", "Send to Zotero", "送到 Zotero")
add("pf_zp_no_key", "Chưa có Zotero user ID và API key. Thêm ở Cài đặt › API & mô hình.",
    "No Zotero user ID and API key yet. Add them in Settings › API & models.",
    "尚未設定 Zotero 使用者 ID 與 API 金鑰。請到「設定 › API 與模型」加入。")
add("pf_zp_none", "Mọi bài trong danh sách đã được gửi rồi.", "Every shortlisted paper was sent already.",
    "候選清單中的論文都已送出。")
add("pf_zp_send", "Gửi {n} bài sang Zotero", "Send {n} papers to Zotero", "將 {n} 篇論文送到 Zotero")
add("pf_zp_confirm", "Thao tác này ghi vào thư viện Zotero online của bạn: {n} bài (kèm ghi chú). Tiếp tục?",
    "This writes to your online Zotero library: {n} papers, each with a note. Go ahead?",
    "這會寫入你的線上 Zotero 文獻庫：{n} 篇論文（各附一則筆記）。要繼續嗎？")
add("pf_zp_yes", "Có, gửi đi", "Yes, send", "是，送出")
add("pf_zp_cancel", "Hủy", "Cancel", "取消")
add("pf_zp_done", "Đã gửi {sent} bài sang Zotero ({failed} lỗi).", "Sent {sent} papers to Zotero ({failed} failed).",
    "已將 {sent} 篇論文送到 Zotero（{failed} 篇失敗）。")
add("pf_zp_err_zp_forbidden", "Zotero từ chối (403): API key chưa có quyền ghi, hoặc user ID sai.",
    "Zotero refused (403): the API key has no write access, or the user ID is wrong.",
    "Zotero 拒絕（403）：API 金鑰沒有寫入權限，或使用者 ID 錯誤。")
add("pf_zp_err_zp_rate_limited", "Zotero đang giới hạn tốc độ. Thử lại sau ít phút.",
    "Zotero is rate limiting. Try again in a few minutes.", "Zotero 正在限制請求速度，請幾分鐘後再試。")
add("pf_zp_err_zp_network", "Không kết nối được api.zotero.org.", "Could not reach api.zotero.org.", "無法連線到 api.zotero.org。")
add("pf_zp_err_zp_http", "Zotero trả lỗi HTTP {status}.", "Zotero answered with HTTP {status}.", "Zotero 回應 HTTP {status}。")
add("pf_zp_err_zp_no_user", "User ID của Zotero phải là một dãy số.", "The Zotero user ID must be a number.",
    "Zotero 使用者 ID 必須是數字。")
add("pf_zp_note_title", "Ghi chú từ Research EZ", "Research EZ notes", "Research EZ 筆記")

# ---------------------------------------------------------------- Settings: Zotero keys + privacy (FB-68, FB-48)
add("pf_set_zot_title", "Zotero (không bắt buộc)", "Zotero (optional)", "Zotero（選用）")
add("pf_set_zot_body",
    "Để **gửi** bài sang thư viện Zotero online: tạo API key có quyền ghi tại [zotero.org/settings/keys]"
    "(https://www.zotero.org/settings/keys); user ID là con số ghi trên trang đó. Để **nhập** một collection thì không "
    "cần key: chỉ cần Zotero 7 đang mở.",
    "To **send** papers to your online Zotero library: create an API key with write access at "
    "[zotero.org/settings/keys](https://www.zotero.org/settings/keys); your user ID is the number shown on that page. "
    "**Importing** a collection needs no key, only Zotero 7 running.",
    "若要把論文**送到**線上 Zotero 文獻庫：請在 [zotero.org/settings/keys](https://www.zotero.org/settings/keys) "
    "建立具寫入權限的 API 金鑰；使用者 ID 是該頁顯示的數字。**匯入**收藏不需要金鑰，只要 Zotero 7 正在執行。")
add("pf_set_zot_user", "Zotero user ID", "Zotero user ID", "Zotero 使用者 ID")
add("pf_set_zot_key", "Zotero API key", "Zotero API key", "Zotero API 金鑰")
add("pf_set_zot_save", "Lưu Zotero", "Save Zotero", "儲存 Zotero")
add("pf_set_zot_saved", "Đã lưu vào .env trên máy này.", "Saved to .env on this computer.", "已儲存到本機的 .env。")
add("pf_set_zot_have", "Đã có key cho user {user}.", "A key is saved for user {user}.", "已為使用者 {user} 儲存金鑰。")
add("pf_set_zot_bad", "User ID phải là số và key không được để trống.", "The user ID must be a number and the key cannot be empty.",
    "使用者 ID 必須是數字，金鑰不可為空。")
add("pf_privacy",
    "🔒 Quyền riêng tư: chữ của các trang PDF bạn cho AI đọc sẽ được gửi tới nhà cung cấp AI bạn chọn (OpenRouter / Gemini). "
    "Key chỉ nằm trong file .env trên máy này; thư viện và PDF ở lại máy bạn.",
    "🔒 Privacy: the text of the PDF pages you let the AI read is sent to the AI provider you choose (OpenRouter / "
    "Gemini). Keys stay in the .env file on this computer; your library and PDFs stay on your machine.",
    "🔒 隱私：你讓 AI 閱讀的 PDF 頁面文字會送到你選擇的 AI 供應商（OpenRouter / Gemini）。金鑰只存在本機的 .env 檔；"
    "文獻庫與 PDF 都留在你的電腦上。")

# ---------------------------------------------------------------- FB-66 new papers since the last search (Screen 1)
add("pf_new_title", "Bài mới từ lần tìm trước", "New since my last search", "自上次搜尋後的新論文")
add("pf_new_help",
    "Chạy lại các truy vấn của một lượt tìm đã lưu, chỉ lấy bài **xuất bản từ ngày đó trở đi** (ngày do nhà xuất bản ghi), "
    "cùng khoảng năm và hạng tạp chí; bỏ qua bài đã có trong danh sách. Chi phí như một lượt tìm.",
    "Runs the queries of a saved search again, only for papers **published on or after that day** (the date the "
    "publisher gives), with the same years and minimum tier; papers already on your shortlist are left out. Costs "
    "the same as one search.",
    "重新執行已儲存搜尋的查詢，只取**該日（含）之後出版**的論文（以出版社標示的日期為準），年份與最低等級相同；"
    "已在候選清單中的論文會略過。費用與一次搜尋相同。")
add("pf_new_btn", "Kiểm tra bài mới", "Check new", "檢查新論文")
add("pf_new_running", "Đang kiểm tra… kết quả hiện ở đây khi xong.", "Checking… the result shows here when it is done.",
    "檢查中……完成後結果會顯示在這裡。")
add("pf_new_pick", "Lượt tìm đã lưu", "Saved search", "已儲存的搜尋")
add("pf_new_run", "{topic} · {date}", "{topic} · {date}", "{topic} · {date}")
add("pf_new_since", "Từ ngày", "Since", "起始日期")
add("pf_new_check", "Kiểm tra ngay", "Check now", "立即檢查")
add("pf_new_none", "Không có bài mới nào xuất bản từ {since} đạt hạng đã chọn.",
    "No new paper published since {since} at the chosen tier.", "自 {since} 以來沒有符合所選等級的新論文。")
add("pf_new_found_n", "{n} bài mới từ {since}. Chọn dòng để giữ, rồi bấm Lưu.",
    "{n} new papers since {since}. Select the rows to keep, then Save.", "自 {since} 以來有 {n} 篇新論文。選取要保留的列後按儲存。")
add("pf_new_save", "Lưu {n} bài vào danh sách", "Save {n} papers to my shortlist", "將 {n} 篇論文存入候選清單")
add("pf_new_saved", "Đã thêm {n} bài vào danh sách.", "Added {n} papers to the shortlist.", "已將 {n} 篇論文加入候選清單。")
add("ev_pf_new_found", "Tìm thấy {n} bài mới từ {since}", "Found {n} new papers since {since}", "自 {since} 以來找到 {n} 篇新論文")
add("bg_kind_newcheck", "Kiểm tra bài mới", "New-paper check", "新論文檢查")

# ---------------------------------------------------------------- FB-72 Zotero import (Screen 1)
add("pf_zi_title", "Nhập từ Zotero", "Import from Zotero", "從 Zotero 匯入")
add("pf_zi_help",
    "Chỉ đọc: thêm bài của một collection Zotero vào danh sách chọn. Cần Zotero 7 đang mở (Cài đặt › Nâng cao: cho phép "
    "ứng dụng khác trên máy này kết nối); nếu không, app đọc một **bản sao** của zotero.sqlite. Không ghi gì vào Zotero.",
    "Read-only: adds the papers of one Zotero collection to your shortlist. Needs Zotero 7 running (Settings › Advanced: "
    "allow other applications on this computer to communicate with Zotero); otherwise the app reads a **copy** of "
    "zotero.sqlite. Nothing is written to Zotero.",
    "唯讀：把某個 Zotero 收藏中的論文加入候選清單。需要 Zotero 7 正在執行（設定 › 進階：允許本機其他應用程式與 Zotero "
    "通訊）；否則本程式會讀取 zotero.sqlite 的**副本**。不會寫入任何資料到 Zotero。")
add("pf_zi_connect", "Kết nối Zotero", "Connect to Zotero", "連線到 Zotero")
add("pf_zi_mode_api", "Đã kết nối Zotero đang chạy (local API).", "Connected to the running Zotero (local API).",
    "已連線到執行中的 Zotero（本機 API）。")
add("pf_zi_mode_snapshot", "Zotero không trả lời, đang đọc bản sao của zotero.sqlite.",
    "Zotero does not answer: reading a copy of zotero.sqlite.", "Zotero 沒有回應：正在讀取 zotero.sqlite 的副本。")
add("pf_zi_none", "Không tìm thấy Zotero: hãy mở Zotero 7 và bật \"cho phép ứng dụng khác kết nối\", rồi bấm lại.",
    "Zotero not found: open Zotero 7, turn on \"allow other applications to communicate\", then try again.",
    "找不到 Zotero：請開啟 Zotero 7 並啟用「允許其他應用程式通訊」，然後再試一次。")
add("pf_zi_collection", "Collection", "Collection", "收藏")
add("pf_zi_no_collections", "Thư viện Zotero này chưa có collection nào.", "This Zotero library has no collection.",
    "這個 Zotero 文獻庫沒有任何收藏。")
add("pf_zi_preview", "Xem trước", "Preview", "預覽")
add("pf_zi_counts", "{new} bài mới · {known} bài đã có trong danh sách", "{new} new · {known} already on the shortlist",
    "新論文 {new} 篇 · 已在清單中 {known} 篇")
add("pf_zi_col_status", "Trạng thái", "Status", "狀態")
add("pf_zi_status_new", "Mới", "New", "新")
add("pf_zi_status_known", "Đã có", "Already there", "已存在")
add("pf_zi_add", "Thêm {n} bài vào danh sách", "Add {n} papers to my shortlist", "將 {n} 篇論文加入候選清單")
add("pf_zi_added", "Đã thêm {n} bài từ Zotero.", "Added {n} papers from Zotero.", "已從 Zotero 加入 {n} 篇論文。")
add("pf_zi_enriched", "Đã khớp {n} bài với OpenAlex (hạng tạp chí, tóm tắt, PDF mở).",
    "{n} papers matched in OpenAlex (journal tier, abstract, open PDF).", "{n} 篇論文已比對到 OpenAlex（期刊等級、摘要、開放 PDF）。")
add("pf_zi_error", "Không đọc được Zotero: {err}", "Could not read Zotero: {err}", "無法讀取 Zotero：{err}")
add("pf_col_title", "Tiêu đề", "Title", "標題")
add("pf_col_year", "Năm", "Year", "年份")
add("pf_col_journal", "Tạp chí", "Journal", "期刊")
add("pf_col_tier", "Hạng", "Tier", "等級")
