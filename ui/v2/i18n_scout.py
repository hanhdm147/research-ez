"""UI text of Research EZ Scout (12/2026): Screens 1-3, the agent's event codes, the SJR file setting,
library links. Same keys in the 3 languages, same str.format params. Merged into V2_TEXT by ui/v2/i18n.py.
"""

from __future__ import annotations

VI, EN, ZH = "🇻🇳 Tiếng Việt", "🇬🇧 English", "🇹🇼 繁體中文"

SCOUT_TEXT = {VI: {}, EN: {}, ZH: {}}


def add(key: str, vi: str, en: str, zh: str) -> None:
    SCOUT_TEXT[VI][key], SCOUT_TEXT[EN][key], SCOUT_TEXT[ZH][key] = vi, en, zh


# ---------------------------------------------------------------- navigation
add("nav_scout", "1. Tìm & chọn bài", "1. Scout & Shortlist", "1. 搜尋與篩選")
add("nav_reader", "2. Đọc bài chính", "2. Key Paper Reader", "2. 關鍵論文閱讀")
add("nav_litreview", "3. Tổng quan & gap", "3. Lit Review & Gaps", "3. 文獻回顧與缺口")
add("sb_scout", "Danh sách chọn: {n} bài · có PDF {pdf} · đã đọc {read} · bài chính ⭐ {star} · thẻ gap {cards}",
    "Shortlist: {n} papers · PDF {pdf} · read {read} · key ⭐ {star} · gap cards {cards}",
    "候選清單：{n} 篇 · 有 PDF {pdf} · 已讀 {read} · 關鍵 ⭐ {star} · 缺口卡 {cards}")

# FB-90 ("Research Lab" look): short step pills in the header card and the KPI tiles
add("step_short_scout", "Tìm & chọn", "Scout", "搜尋篩選")
add("step_short_reader", "Đọc", "Read", "閱讀")
add("step_short_litreview", "Tổng quan & gap", "Review & gaps", "回顧與缺口")
add("kpi_shortlist", "Bài đã chọn", "Shortlisted", "候選論文")
add("kpi_pdf", "Có PDF", "With PDF", "有 PDF")
add("kpi_read", "Đã đọc bằng AI", "Read by AI", "已由 AI 閱讀")
add("kpi_star", "Bài chính", "Key papers", "關鍵論文")
add("kpi_cards", "Thẻ gap", "Gap cards", "缺口卡")
# FB-91 ("Spark" look): the next action on the featured stat card
add("kpi_next_scout", "Tiếp: trò chuyện với đội agent", "Next: chat with the agents", "下一步：與代理聊聊")
add("kpi_next_pdf", "Tiếp: thêm {n} PDF", "Next: add {n} PDF(s)", "下一步：加入 {n} 份 PDF")
add("kpi_next_read", "Tiếp: đọc {n} bài", "Next: read {n} paper(s)", "下一步：閱讀 {n} 篇")
add("kpi_next_frame", "Tiếp: lập thẻ gap", "Next: frame a gap", "下一步：建立缺口卡")
add("kpi_next_cards", "{n} thẻ gap", "{n} gap card(s)", "{n} 張缺口卡")

# ---------------------------------------------------------------- Screen 1: Scout & Shortlist
add("sc_caption",
    "Nhập một chủ đề rộng: agent LangGraph lập truy vấn, tìm trên OpenAlex, xếp hạng theo độ liên quan và hạng tạp chí, rồi dừng để bạn chọn bài.",
    "Enter a broad topic: a LangGraph agent plans queries, searches OpenAlex, ranks by relevance and journal tier, then stops for you to pick papers.",
    "輸入一個廣泛主題：LangGraph 代理會規劃查詢、搜尋 OpenAlex、依相關性與期刊等級排序，然後停下來讓您挑選論文。")
add("help_page_scout",
    "**1. Tìm & chọn bài**\n\n- **Chủ đề**, **khoảng năm**, **hạng tạp chí tối thiểu** (mặc định Hạng 2+).\n- Agent chạy: lập truy vấn (AI) → tìm OpenAlex (Python) → xếp hạng + tóm tắt 1 dòng Motivation / RQ từ abstract (một lần gọi AI) → **dừng chờ bạn duyệt** → (tùy chọn) snowball → lưu.\n- Bấm vào một dòng để mở thẻ bài (thông tin + abstract), rồi **Giữ** hoặc **Đóng**. **Lọc dữ liệu** nằm dưới bảng; **Tra cứu lịch sử trò chuyện** mở lại bảng của các lượt tìm cũ.\n- Đóng app giữa chừng: lần sau mở lại vẫn tiếp tục được.",
    "**1. Scout & Shortlist**\n\n- **Topic**, **year range**, **minimum journal tier** (default Tier 2+).\n- The agent runs: plan queries (AI) → search OpenAlex (Python) → rank + one-line Motivation / RQ from the abstract (one AI call) → **stops for your review** → (optional) snowball → save.\n- Click a row to open the paper card (details + abstract), then **Keep** or **Close**. **Filter data** sits under the table; **Chat history** reopens the table of an earlier search.\n- Close the app mid-way: you can resume next time.",
    "**1. 搜尋與篩選**\n\n- **主題**、**年份範圍**、**最低期刊等級**（預設第 2 級以上）。\n- 代理流程：規劃查詢（AI）→ 搜尋 OpenAlex（Python）→ 排序並從摘要寫一行動機／研究問題（一次 AI 呼叫）→ **停下等您審閱** →（可選）滾雪球 → 儲存。\n- 點選一列開啟論文卡（資訊與摘要），再按**保留**或**關閉**。**篩選資料**在表格下方；**聊天紀錄**可重新開啟先前搜尋的表格。\n- 中途關閉應用程式：下次仍可繼續。")
add("sc_topic", "Chủ đề", "Topic", "主題")
add("sc_topic_ph", "vd: algorithm aversion", "e.g. algorithm aversion", "例如：algorithm aversion")
add("sc_topic_needed", "Hãy nhập chủ đề (ít nhất 3 ký tự).", "Enter a topic (at least 3 characters).",
    "請輸入主題（至少 3 個字元）。")
add("sc_years", "Năm xuất bản", "Publication years", "出版年份")
add("sc_min_tier", "Hạng tạp chí tối thiểu", "Minimum journal tier", "最低期刊等級")
add("sc_min_tier_help",
    "Hạng 1 = FT50 (2026) / UTD24 / AIS-11. Hạng 2 = Na Uy cấp 2, ABDC A*/A, SJR Q1 (file chính thức) hoặc Q1 ước tính. Hạng 3 = Na Uy cấp 1, ABDC B/C, tạp chí lõi CWTS, DOAJ. Tạp chí đạt nhiều tín hiệu thì lấy hạng cao nhất.",
    "Tier 1 = FT50 (2026) / UTD24 / AIS-11. Tier 2 = Norwegian level 2, ABDC A*/A, SJR Q1 (official file) or estimated Q1. Tier 3 = Norwegian level 1, ABDC B/C, CWTS core journal, DOAJ. The highest tier among all signals wins.",
    "第 1 級 = FT50（2026）/ UTD24 / AIS-11。第 2 級 = 挪威第 2 級、ABDC A*/A、SJR Q1（官方檔案）或估計 Q1。第 3 級 = 挪威第 1 級、ABDC B/C、CWTS 核心期刊、DOAJ。多個訊號時取最高等級。")
add("sc_tier_1", "Chỉ Hạng 1", "Tier 1 only", "僅第 1 級")
add("sc_tier_2", "Hạng 2+", "Tier 2+", "第 2 級以上")
add("sc_tier_3", "Hạng 3+", "Tier 3+", "第 3 級以上")
add("sc_tier_0", "Tất cả", "All", "全部")
add("sc_own_queries", "Truy vấn của bạn (tùy chọn)", "Your own queries (optional)", "自訂查詢（可選）")
add("sc_own_queries_label", "Mỗi dòng một truy vấn; để trống thì AI lập truy vấn.",
    "One query per line; leave empty and the AI plans them.", "每行一個查詢；留空則由 AI 規劃。")
add("sc_no_openalex", "Chưa có khóa OpenAlex: vào Cài đặt → Khóa API (miễn phí).",
    "No OpenAlex key yet: open Settings → API keys (free).", "尚未設定 OpenAlex 金鑰：請到「設定 → API 金鑰」（免費）。")
add("sc_no_llm", "Chưa có khóa AI: agent vẫn chạy, nhưng truy vấn chỉ là chủ đề và không có tóm tắt Motivation / RQ.",
    "No AI key: the agent still runs, but the query is the topic itself and there is no Motivation / RQ draft.",
    "尚未設定 AI 金鑰：代理仍可執行，但查詢僅為主題本身，且不會產生動機／研究問題草稿。")
add("sc_running", "Agent đang chạy…", "The agent is running…", "代理執行中…")
add("sc_paused", "Agent đã dừng: đến lượt bạn duyệt", "The agent stopped: your review", "代理已暫停：輪到您審閱")
add("sc_finished", "Agent đã xong", "The agent finished", "代理已完成")
add("sc_failed", "Agent gặp lỗi", "The agent hit a problem", "代理發生問題")
add("sc_error", "Lỗi: {err}", "Problem: {err}", "問題：{err}")
add("sc_node_plan_queries", "① Lập truy vấn (AI)", "① Plan queries (AI)", "① 規劃查詢（AI）")
add("sc_node_search_openalex", "② Tìm trên OpenAlex", "② Search OpenAlex", "② 搜尋 OpenAlex")
add("sc_node_score_and_draft", "③ Xếp hạng & tóm tắt", "③ Rank & draft", "③ 排序與草擬")
add("sc_node_human_review", "④ Bạn duyệt", "④ Your review", "④ 您的審閱")
add("sc_node_snowball", "⑤ Snowball trích dẫn", "⑤ Citation snowball", "⑤ 引用滾雪球")
add("sc_node_persist_library", "⑥ Lưu vào danh sách", "⑥ Save to shortlist", "⑥ 存入候選清單")
add("sc_review_title_main", "Chọn bài để đọc kỹ", "Pick papers to read closely", "挑選要精讀的論文")
add("sc_review_title_snow", "Vòng snowball: bài liên quan đến bài bạn chọn", "Snowball round: papers linked to your picks",
    "滾雪球回合：與您所選論文相關的論文")
add("sc_counter", "Đang hiện {shown} / {after} bài đạt {tier} (trong {unique} bài khác nhau) · {seconds} giây · ${cost}",
    "Showing {shown} / {after} papers at {tier} (of {unique} unique) · {seconds} s · ${cost}",
    "顯示 {shown} / {after} 篇符合 {tier} 的論文（共 {unique} 篇不重複）· {seconds} 秒 · ${cost}")
add("sc_from_cache", "Không kết nối được OpenAlex: đang hiện kết quả đã lưu của lần tìm trước.",
    "OpenAlex could not be reached: showing the saved result of an earlier search.",
    "無法連線 OpenAlex：顯示先前搜尋儲存的結果。")
add("sc_snow_help", "Các bài được ít nhất 2 bài bạn chọn trích dẫn (hoặc trích dẫn ít nhất 2 bài đó) được ưu tiên.",
    "Papers cited by at least 2 of your picks (or citing at least 2 of them) come first.",
    "至少被您 2 篇所選論文引用（或引用其中至少 2 篇）的論文優先。")
add("sc_nothing_shown", "Không có bài nào đạt hạng tối thiểu. Hãy hạ hạng tối thiểu hoặc đổi chủ đề.",
    "No paper meets the minimum tier. Lower the minimum tier or change the topic.",
    "沒有論文達到最低等級。請降低最低等級或更換主題。")
add("sc_keep", "Giữ bài này", "Keep this paper", "保留此論文")
add("sc_cites", "{n} trích dẫn", "{n} citations", "{n} 次引用")
add("sc_score", "điểm {s}", "score {s}", "分數 {s}")
add("sc_in_shortlist", "đã có trong danh sách", "already in shortlist", "已在候選清單中")
add("sc_signals", "Tín hiệu hạng: {signals}", "Tier signals: {signals}", "等級訊號：{signals}")
add("sc_unranked", "Chưa xếp hạng (không có trong danh sách đã nạp)", "Unranked (not in loaded lists)",
    "未分級（不在已載入清單中）")
add("sc_unranked_help",
    "Có thể là tạp chí mới, tên chưa khớp hoặc không nằm trong danh sách nào đã nạp. Không có nghĩa là chất lượng thấp.",
    "May be a new or unmatched journal, or one outside the loaded lists. It does not mean low quality.",
    "可能是新期刊、名稱未比對成功，或不在已載入的清單中。不代表品質低。")
add("sc_est_help",
    "Q1 / Q2 (ước tính) KHÔNG phải SJR: xếp theo số trích dẫn trung bình 2 năm (OpenAlex) giữa các tạp chí lõi cùng lĩnh vực con. Muốn dùng SJR chính thức: Cài đặt → File SJR.",
    "Q1 / Q2 (est.) is NOT SJR: the journal's 2-year mean citedness (OpenAlex) ranked among the core journals of the same subfield. For the official SJR: Settings → SJR file.",
    "Q1 / Q2（估計）並非 SJR：依 OpenAlex 的兩年平均被引次數，在同一子領域核心期刊中排名。如需官方 SJR：設定 → SJR 檔案。")
add("sc_badge_review", "Tổng quan", "Review", "綜述")
add("sc_badge_seminal", "Kinh điển (>300 trích dẫn)", "Seminal (>300 cites)", "經典（>300 次引用）")
add("sc_badge_recent", "Mới", "Recent", "最新")
add("sc_badge_no_abstract", "Thiếu abstract", "No abstract", "缺少摘要")
add("sc_cited_by_picks", "Được {n} bài bạn chọn trích dẫn", "Cited by {n} of your picks", "被您選的 {n} 篇引用")
add("sc_cites_picks", "Trích dẫn {n} bài bạn chọn", "Cites {n} of your picks", "引用您選的 {n} 篇")
add("sc_motivation", "Motivation", "Motivation", "研究動機")
add("sc_rq", "Research question", "Research question", "研究問題（Research question）")   # FB-107
add("sc_draft_note", "Nháp AI từ abstract, chưa kiểm tra với PDF.", "AI draft from the abstract, not checked against the PDF.",
    "依摘要產生的 AI 草稿，尚未與 PDF 核對。")
add("sc_abstract", "Abstract", "Abstract", "摘要")
add("sc_no_abstract_text", "OpenAlex và Crossref đều không có abstract của bài này.",
    "Neither OpenAlex nor Crossref has an abstract for this paper.", "OpenAlex 與 Crossref 都沒有這篇論文的摘要。")
add("sc_curiosity", "Điều gì ở RQ này làm bạn tò mò? (tùy chọn)", "What makes you curious about this RQ? (optional)",
    "這個研究問題哪裡讓您好奇？（可選）")
add("sc_curiosity_ph", "5–10 chữ", "5–10 words", "5–10 個字")
add("sc_snow_toggle", "Tìm thêm bài trích dẫn / được trích dẫn bởi các bài đã chọn (snowball)",
    "Also find papers cited by / citing my picks (snowball)", "同時尋找被所選論文引用或引用所選論文的論文（滾雪球）")
add("sc_snow_toggle_help", "Một vòng duyệt nữa, chỉ với các bài liên kết nhiều nhất và đạt hạng tối thiểu.",
    "One more review round, only with the most linked papers that meet the minimum tier.",
    "再一輪審閱，只包含連結最多且達到最低等級的論文。")
add("sc_save_picks", "Lưu {n} bài đã chọn", "Save {n} picks", "儲存 {n} 篇所選論文")
add("sc_done", "Đã lưu {kept} bài. Danh sách hiện có {total} bài.", "Saved {kept} papers. The shortlist now holds {total}.",
    "已儲存 {kept} 篇。候選清單目前共 {total} 篇。")
add("sc_go_reader", "Đọc các bài đã chọn →", "Read the picked papers →", "閱讀所選論文 →")
add("sc_new_search", "Tìm chủ đề khác", "New search", "新的搜尋")
add("sc_topic_now", "Chủ đề: {topic}", "Topic: {topic}", "主題：{topic}")
add("sc_pending", "Có {n} lượt tìm đang chờ bạn duyệt.", "{n} search(es) wait for your review.", "有 {n} 次搜尋等待您審閱。")
add("sc_pending_pick", "Lượt tìm", "Search", "搜尋")
add("sc_pending_open", "Tiếp tục duyệt", "Resume review", "繼續審閱")
add("sc_shortlist_now", "**Danh sách đã chọn: {n} bài** (Hạng 1: {t1} · bài chính ⭐ {star})",
    "**Shortlist: {n} papers** (Tier 1: {t1} · key ⭐ {star})", "**候選清單：{n} 篇**（第 1 級：{t1} · 關鍵 ⭐ {star}）")

# agent / search event codes (live step log)
add("ev_sc_queries_llm", "AI lập {n} truy vấn", "AI planned {n} queries", "AI 規劃了 {n} 個查詢")
add("ev_sc_queries_user", "Dùng {n} truy vấn của bạn", "Using your {n} queries", "使用您的 {n} 個查詢")
add("ev_sc_queries_fallback", "Không dùng AI: tìm theo chính chủ đề ({n} truy vấn)",
    "No AI: searching the topic itself ({n} queries)", "未使用 AI：直接以主題搜尋（{n} 個查詢）")
add("ev_sc_search_done",
    "{returned} kết quả → {unique} bài khác nhau → {after_tier} đạt hạng → hiện {shown} · {seconds} giây · ${cost}",
    "{returned} hits → {unique} unique papers → {after_tier} at tier → {shown} shown · {seconds} s · ${cost}",
    "{returned} 筆結果 → {unique} 篇不重複 → {after_tier} 篇達等級 → 顯示 {shown} 篇 · {seconds} 秒 · ${cost}")
add("ev_sc_abstracts_filled", "Crossref bổ sung {found} abstract", "Crossref filled {found} abstracts",
    "Crossref 補上 {found} 篇摘要")
add("ev_sc_drafts_done", "AI tóm tắt Motivation / RQ cho {n} / {of} bài (1 lần gọi)",
    "AI drafted Motivation / RQ for {n} / {of} papers (1 call)", "AI 為 {n} / {of} 篇論文草擬動機／研究問題（1 次呼叫）")
add("ev_sc_drafts_failed", "AI chưa tóm tắt được ({err}); bạn vẫn duyệt được", "No AI drafts ({err}); you can still review",
    "AI 未能草擬（{err}）；您仍可審閱")
add("ev_sc_drafts_skipped", "Không có khóa AI: bỏ qua tóm tắt {n} bài", "No AI key: {n} drafts skipped",
    "無 AI 金鑰：略過 {n} 篇草稿")
add("ev_sc_review_done", "Vòng {round}: bạn giữ {kept} / {shown} bài", "Round {round}: you kept {kept} / {shown}",
    "第 {round} 輪：您保留 {kept} / {shown} 篇")
add("ev_sc_snowball_done", "Từ {seeds} bài đã chọn: {found} bài liên kết, {linked} liên kết mạnh, hiện {shown}",
    "From {seeds} picks: {found} linked papers, {linked} strongly linked, {shown} shown",
    "從 {seeds} 篇所選論文：{found} 篇相關、{linked} 篇強相關、顯示 {shown} 篇")
add("ev_sc_saved", "Đã lưu {n} bài vào danh sách", "Saved {n} papers to the shortlist", "已將 {n} 篇存入候選清單")
add("ev_sc_searched", "{queries} truy vấn: {returned} kết quả, {unique} bài khác nhau",
    "{queries} queries: {returned} hits, {unique} unique", "{queries} 個查詢：{returned} 筆結果，{unique} 篇不重複")
add("ev_sc_abstracts", "Crossref: {found} / {tried} abstract", "Crossref: {found} / {tried} abstracts",
    "Crossref：{found} / {tried} 篇摘要")
add("ev_sc_from_cache", "Dùng kết quả đã lưu ngày {saved}", "Using the result saved on {saved}", "使用 {saved} 儲存的結果")
add("ev_sc_snowball", "Snowball: {seeds} bài gốc, {linked} liên kết, {fetched} đã tải",
    "Snowball: {seeds} seeds, {linked} linked, {fetched} fetched", "滾雪球：{seeds} 篇起點、{linked} 篇相關、已取得 {fetched} 篇")

# ---------------------------------------------------------------- Screen 2: Key Paper Reader
add("rd_caption",
    "Chỉ cần PDF của các bài đã chọn. AI đọc các trang quan trọng (một lần gọi mỗi bài); mỗi ý có số trang và được kiểm tra với PDF.",
    "PDFs only for your picks. The AI reads the key pages (one call per paper); every item has a page and is checked against the PDF.",
    "只需所選論文的 PDF。AI 閱讀重點頁面（每篇一次呼叫）；每個項目都有頁碼並與 PDF 核對。")
add("help_page_reader",
    "**2. Đọc bài chính**\n\n- Chọn bài, đưa PDF vào (tải bản truy cập mở hoặc tự tải lên).\n- **Đọc bằng AI**: Python chọn trang (mở đầu, giả thuyết/kết quả, hạn chế/kết luận), AI trả về Motivation, RQ, phương pháp, giả thuyết (được ủng hộ hay không), hạn chế, hướng nghiên cứu.\n- ✅ **Đã kiểm p.X**: câu trích có trên trang đó. ⚠ **Diễn giải, cần xem**: không tìm thấy nguyên văn.\n- 👁 mở trang PDF với câu được tô vàng; ✏️ sửa; ⭐ đánh dấu bài chính.",
    "**2. Key Paper Reader**\n\n- Pick a paper, add its PDF (fetch the open-access copy or upload it).\n- **Read with AI**: Python picks the pages (introduction, hypotheses/results, limitations/conclusion); the AI returns Motivation, RQ, method, hypotheses (supported or not), limitations, future research.\n- ✅ **Verified p.X**: the quote is on that page. ⚠ **Paraphrased – check**: the exact words were not found.\n- 👁 opens the PDF page with the quote boxed; ✏️ edit; ⭐ mark a key paper.",
    "**2. 關鍵論文閱讀**\n\n- 選擇論文並加入 PDF（取得開放取用版本或自行上傳）。\n- **用 AI 閱讀**：Python 選頁（引言、假設／結果、限制／結論），AI 回傳動機、研究問題、方法、假設（是否獲支持）、限制、未來研究。\n- ✅ **已核對 第 X 頁**：引文在該頁。⚠ **轉述，請檢查**：找不到原文。\n- 👁 開啟標示引文的 PDF 頁面；✏️ 編輯；⭐ 標記關鍵論文。")
add("rd_empty", "Chưa có bài nào trong danh sách. Hãy trò chuyện với đội agent ở màn 1.", "The shortlist is empty. Chat with the agent team on screen 1.",
    "候選清單是空的。請在第 1 頁與代理團隊聊聊。")
add("rd_go_scout", "← Mở màn 1. Tìm & chọn bài", "← Open 1. Scout & Shortlist", "← 開啟 1. 搜尋與篩選")
add("rd_status", "{n} bài · có PDF {pdf} · đã đọc {read} · bài chính ⭐ {star}", "{n} papers · PDF {pdf} · read {read} · key ⭐ {star}",
    "{n} 篇 · 有 PDF {pdf} · 已讀 {read} · 關鍵 ⭐ {star}")
add("rd_pick", "Bài", "Paper", "論文")
add("rd_star", "⭐ Bài chính", "⭐ Key paper", "⭐ 關鍵論文")
add("rd_curiosity", "Bạn tò mò: {note}", "You were curious about: {note}", "您好奇的是：{note}")
add("rd_need_pdf", "Cần PDF của bài này.", "This paper needs its PDF.", "這篇論文需要 PDF。")
add("rd_oa_link", "Bản truy cập mở: [mở PDF]({url})", "Open-access copy: [open the PDF]({url})", "開放取用版本：[開啟 PDF]({url})")
add("rd_doi_link", "Trang bài báo: [{url}]({url})", "Publisher page: [{url}]({url})", "出版社頁面：[{url}]({url})")
add("rd_upload", "Tải PDF lên", "Upload the PDF", "上傳 PDF")
add("rd_use_pdf", "Dùng PDF này", "Use this PDF", "使用此 PDF")
add("rd_fetch_oa", "⬇️ Tải bản truy cập mở", "⬇️ Fetch open-access PDF", "⬇️ 取得開放取用 PDF")
add("rd_fetch_failed", "Không tải được bản truy cập mở ({error}). Hãy mở qua thư viện hoặc tự tải lên.",
    "The open-access copy could not be fetched ({error}). Open it via your library or upload it.",
    "無法取得開放取用版本（{error}）。請透過圖書館開啟或自行上傳。")
add("rd_links", "Liên kết", "Links", "連結")
add("rd_link_doi", "DOI", "DOI", "DOI")
add("rd_link_scholar", "Google Scholar", "Google Scholar", "Google Scholar")
add("rd_link_library", "Mở qua thư viện", "Open via library", "透過圖書館開啟")
add("rd_apa", "Trích dẫn APA 7 (bấm biểu tượng để sao chép)", "APA 7 citation (click the icon to copy)",
    "APA 7 引用（點圖示複製）")
add("rd_read", "🤖 Đọc bằng AI", "🤖 Read with AI", "🤖 用 AI 閱讀")
add("rd_reread", "🤖 Đọc lại", "🤖 Read again", "🤖 重新閱讀")
add("rd_reading", "AI đang đọc các trang đã chọn… (model miễn phí: thường 1–2 phút)", "The AI is reading the selected pages… (free models: usually 1–2 minutes)", "AI 正在閱讀所選頁面…（免費模型：通常 1–2 分鐘）")
add("rd_no_llm", "Chưa có khóa AI: vào Cài đặt → Khóa API.", "No AI key: open Settings → API keys.",
    "尚未設定 AI 金鑰：請到「設定 → API 金鑰」。")
add("rd_failed", "AI chưa trả lời được: {err}", "The AI could not answer: {err}", "AI 無法回答：{err}")
add("rd_pages_sent", "Trang PDF đã gửi: {pages}", "PDF pages sent: {pages}", "已送出的 PDF 頁：{pages}")
add("rd_not_read", "Chưa đọc. Bấm \"Đọc bằng AI\".", "Not read yet. Click \"Read with AI\".", "尚未閱讀。請按「用 AI 閱讀」。")
add("rd_f_motivation", "Motivation", "Motivation", "研究動機")
add("rd_f_rq", "Câu hỏi nghiên cứu", "Research question", "研究問題")
add("rd_f_method", "Phương pháp", "Method", "研究方法")
add("rd_f_hypothesis", "Giả thuyết & kết quả", "Hypotheses & results", "假設與結果")
add("rd_f_limitation", "Hạn chế (tác giả nêu)", "Limitations (stated by the authors)", "限制（作者所述）")
add("rd_f_future", "Hướng nghiên cứu tương lai (tác giả nêu)", "Future research (stated by the authors)", "未來研究（作者所述）")
add("rd_verified", "§ Đã kiểm p.{page}", "§ Verified p.{page}", "§ 已核對 第 {page} 頁")
add("rd_paraphrased", "⚠ Diễn giải, cần xem", "⚠ Paraphrased – check", "⚠ 轉述，請檢查")
add("rd_edited", "✏️ Bạn đã sửa", "✏️ Edited by you", "✏️ 您已編輯")
add("rd_open_pdf", "Mở trang PDF, câu trích được tô vàng", "Open the PDF page with the quote boxed", "開啟 PDF 頁面並標示引文")
add("rd_edit", "Sửa", "Edit", "編輯")
add("rd_result", "Kết quả", "Result", "結果")
add("rd_save", "Lưu", "Save", "儲存")
add("rd_res_supported", "Được ủng hộ", "Supported", "獲支持")
add("rd_res_not_supported", "Không được ủng hộ", "Not supported", "未獲支持")
add("rd_res_partial", "Ủng hộ một phần", "Partly supported", "部分支持")
add("rd_res_unclear", "Chưa rõ", "Unclear", "不明")

# ---------------------------------------------------------------- Screen 3: Lit Review & Gap Leads
add("lr_caption",
    "Bảng tổng quan, các gap do chính tác giả nêu (nguyên văn, có trang) và thẻ Gap Framing để mang đi gặp thầy.",
    "The review table, the gaps the authors state themselves (verbatim, with pages) and Gap Framing cards to take to your advisor.",
    "文獻總表、作者自己指出的缺口（原文、附頁碼），以及帶去與指導教授討論的缺口框架卡。")
add("help_page_litreview",
    "**3. Tổng quan & gap**\n\n- **Nhật ký tìm & lọc**: số bài ở mỗi bước (kiểu PRISMA).\n- **Bảng tổng quan**: trích dẫn, tạp chí, Motivation, RQ, giả thuyết & kết quả, phương pháp, hạn chế.\n- **Gap do tác giả nêu**: tick 2–3 câu, bấm **Tạo thẻ Gap Framing**.\n- Thẻ có 4 ô: *Điều đã biết* (AI có thể nháp 2 câu chỉ từ các câu đã chọn), *Khoảng trống* (chính các câu trích), *RQ & phạm vi* và *Đóng góp* (bạn tự viết; AI không viết).\n- Xuất Excel, .bib và gói họp thầy 1 trang (.html).",
    "**3. Lit Review & Gaps**\n\n- **Search & screening log**: counts at every step (PRISMA-style).\n- **Review table**: citation, journal, Motivation, RQ, hypotheses & results, method, limitations.\n- **Author-stated gaps**: tick 2–3 quotes, click **Create Gap Framing card**.\n- A card has 4 boxes: *What is known* (the AI may draft 2 sentences from the selected quotes only), *Observed gap* (the quotes themselves), *RQ & scope* and *Contribution* (you write them; the AI does not).\n- Export Excel, .bib and a one-page advisor packet (.html).",
    "**3. 文獻回顧與缺口**\n\n- **搜尋與篩選紀錄**：每一步的數量（PRISMA 風格）。\n- **文獻總表**：引用、期刊、動機、研究問題、假設與結果、方法、限制。\n- **作者指出的缺口**：勾選 2–3 句，按**建立缺口框架卡**。\n- 卡片有 4 欄：*已知內容*（AI 可僅根據所選引文草擬 2 句）、*觀察到的缺口*（引文本身）、*研究問題與範圍*與*貢獻*（由您撰寫；AI 不寫）。\n- 匯出 Excel、.bib 與一頁的指導會議資料（.html）。")
add("lr_log_title", "🧾 Nhật ký tìm & lọc", "🧾 Search & screening log", "🧾 搜尋與篩選紀錄")
add("lr_log_n_returned", "Kết quả OpenAlex", "OpenAlex hits", "OpenAlex 結果")
add("lr_log_n_unique", "Bài khác nhau", "Unique papers", "不重複論文")
add("lr_log_n_after_tier", "Đạt hạng", "At minimum tier", "達最低等級")
add("lr_log_n_shown", "Đã xem", "Screened", "已篩選")
add("lr_log_n_kept", "Giữ lại", "Kept", "保留")
add("lr_log_n_snow_found", "Snowball tìm thấy", "Snowball found", "滾雪球找到")
add("lr_log_n_snow_shown", "Snowball đã xem", "Snowball screened", "滾雪球已篩選")
add("lr_log_n_snow_kept", "Snowball giữ lại", "Snowball kept", "滾雪球保留")
add("lr_log_n_with_pdf", "Có PDF", "With PDF", "有 PDF")
add("lr_log_n_read", "Đã đọc bằng AI", "Read by AI", "已由 AI 閱讀")   # same count and words as kpi_read (05/12)
add("lr_log_n_key", "Bài chính", "Key papers", "關鍵論文")
add("lr_log_runs", "{n} lượt tìm", "{n} search runs", "{n} 次搜尋")
add("lr_run_line", "{date} · {topic} · {queries} · {years} · {tier} · {returned} kết quả → giữ {kept}",
    "{date} · {topic} · {queries} · {years} · {tier} · {returned} hits → {kept} kept",
    "{date} · {topic} · {queries} · {years} · {tier} · {returned} 筆結果 → 保留 {kept}")
add("lr_table_title", "Bảng tổng quan", "Review table", "文獻總表")
add("lr_abstract_only", "{n} bài chưa đọc PDF: Motivation / RQ là nháp từ abstract.",
    "{n} papers not read yet: their Motivation / RQ are abstract drafts.", "{n} 篇尚未閱讀 PDF：其動機／研究問題為摘要草稿。")
add("lr_col_citation", "Trích dẫn", "Citation", "引用")
add("lr_col_journal", "Tạp chí", "Journal", "期刊")
add("lr_col_motivation", "Motivation", "Motivation", "研究動機")
add("lr_col_rq", "Câu hỏi nghiên cứu", "Research question", "研究問題")
add("lr_col_hypotheses", "Giả thuyết & kết quả", "Key hypotheses & results", "主要假設與結果")
add("lr_col_method", "Phương pháp", "Method", "研究方法")
add("lr_col_limitations", "Hạn chế", "Limitations", "限制")
add("lr_col_future", "Hướng tương lai", "Future research", "未來研究")
add("lr_col_curiosity", "Vì sao tôi chọn", "Why I picked it", "我為何選它")
add("lr_col_doi", "DOI", "DOI", "DOI")
add("lr_col_key", "Bài chính", "Key paper", "關鍵論文")
add("lr_col_known", "Điều đã biết", "What is known", "已知內容")
add("lr_col_observed", "Khoảng trống quan sát được", "Observed gap", "觀察到的缺口")
add("lr_col_rq_scope", "RQ & phạm vi", "RQ & scope", "研究問題與範圍")
add("lr_col_contribution", "Đóng góp", "Contribution", "貢獻")
add("lr_col_card", "Thẻ Gap Framing", "Gap framing card", "缺口框架卡")
add("lr_col_quote", "Câu trích", "Quote", "引文")
add("lr_col_page", "Trang PDF", "PDF page", "PDF 頁")
add("lr_col_paper", "Bài", "Paper", "論文")
add("lr_col_kind", "Loại", "Kind", "類型")
add("lr_col_verify", "Kiểm tra câu trích", "Quote check", "引文核對")
add("lr_col_log", "Nhật ký tìm & lọc", "Search & screening log", "搜尋與篩選紀錄")
add("lr_col_count", "Số lượng", "Count", "數量")
add("lr_col_step", "Bước", "Step", "步驟")
add("lr_col_packet_title", "Tài liệu họp với thầy hướng dẫn", "Advisor meeting packet", "指導教授會議資料")
add("lr_col_generated", "Tạo ngày", "Generated", "產生日期")
add("lr_col_weak", "Mọi câu trích đều từ cùng một bài.", "All quotes come from one paper.", "所有引文都來自同一篇論文。")
add("lr_leads_title", "Gap do chính tác giả nêu", "Author-stated gap leads", "作者指出的缺口線索")
add("lr_leads_help", "Hạn chế và hướng nghiên cứu tương lai, nguyên văn, có trang PDF. Tick 2–3 câu để tạo một thẻ.",
    "Limitations and future research, verbatim, with PDF pages. Tick 2–3 quotes to build a card.",
    "限制與未來研究，原文並附 PDF 頁碼。勾選 2–3 句以建立一張卡片。")
add("lr_no_leads", "Chưa có. Hãy đọc bài bằng AI ở màn 2.", "None yet. Read papers with the AI on screen 2.",
    "尚無。請在第 2 頁用 AI 閱讀論文。")
add("lr_pick", "Chọn câu này", "Pick this quote", "選擇此引文")
add("lr_picked", "Đã chọn {n} câu (tốt nhất 2–3, từ nhiều bài khác nhau).",
    "{n} quotes picked (best: 2–3, from different papers).", "已選 {n} 句（最好 2–3 句，來自不同論文）。")
add("lr_cards_title", "Thẻ Gap Framing", "Gap Framing cards", "缺口框架卡")
add("lr_cards_help", "Một trang nháp ý tưởng có bằng chứng để mang đi gặp thầy. AI không viết RQ và Đóng góp.",
    "A one-page, evidence-backed idea draft for your advisor meeting. The AI does not write the RQ or the Contribution.",
    "一頁有證據支持的構想草稿，用於與指導教授討論。AI 不撰寫研究問題與貢獻。")
add("lr_new_card", "➕ Tạo thẻ Gap Framing", "➕ Create Gap Framing card", "➕ 建立缺口框架卡")
add("lr_card_title", "Tên thẻ", "Card title", "卡片名稱")
add("lr_card_title_ph", "vd: Né tránh thuật toán trong dịch vụ du lịch", "e.g. Algorithm aversion in tourism services",
    "例如：旅遊服務中的演算法厭惡")
add("lr_weak_gap", "⚠ Gap còn yếu: mọi câu trích đều từ cùng một bài. Một gap mạnh hơn khi nhiều bài cùng nhắc tới.",
    "⚠ Weak gap: every quote comes from the same paper. A gap is stronger when several papers point to it.",
    "⚠ 缺口較弱：所有引文都來自同一篇論文。多篇論文共同指出的缺口更有力。")
add("lr_draft_known", "🤖 Nháp \"Điều đã biết\" từ các câu này", "🤖 Draft \"What is known\" from these quotes",
    "🤖 根據這些引文草擬「已知內容」")
add("lr_draft_known_help", "Một lần gọi AI, tối đa 2 câu, chỉ dùng các câu trích đã chọn.",
    "One AI call, at most 2 sentences, using only the selected quotes.", "一次 AI 呼叫，最多 2 句，只使用所選引文。")
add("lr_known_draft", "Nháp AI: {text}", "AI draft: {text}", "AI 草稿：{text}")
add("lr_use_draft", "Dùng nháp này", "Use this draft", "使用此草稿")
add("lr_rq_ph", "Câu hỏi bạn thật sự muốn trả lời, và phạm vi (bối cảnh, đối tượng, phương pháp)",
    "The question you really want to answer, and its scope (context, population, method)",
    "您真正想回答的問題及其範圍（情境、對象、方法）")
add("lr_contribution_ph", "Trả lời được RQ này thì đóng góp gì mới?", "If you answer this RQ, what is new?",
    "如果回答了這個研究問題，新的貢獻是什麼？")
add("lr_user_only", "Ô 3 và 4 do bạn tự viết.", "Boxes 3 and 4 are yours to write.", "第 3、4 欄由您撰寫。")
add("lr_save_card", "Lưu thẻ", "Save card", "儲存卡片")
add("lr_delete_card", "Xóa thẻ", "Delete card", "刪除卡片")
add("lr_saved", "Đã lưu", "Saved", "已儲存")
add("lr_export_title", "Xuất file", "Export", "匯出")
add("lr_dl_xlsx", "📊 Excel", "📊 Excel", "📊 Excel")
add("lr_dl_bib", "📚 .bib", "📚 .bib", "📚 .bib")
add("lr_dl_packet", "📄 Gói họp thầy (.html)", "📄 Advisor packet (.html)", "📄 指導會議資料（.html）")
add("lr_dl_packet_help", "Một trang HTML mở offline; in ra PDF từ trình duyệt.", "One HTML page that opens offline; print to PDF from the browser.",
    "一個可離線開啟的 HTML 頁面；可在瀏覽器列印成 PDF。")

# ---------------------------------------------------------------- Settings: SJR file, library proxy
add("sjr_title", "📈 File SJR (tùy chọn)", "📈 SJR file (optional)", "📈 SJR 檔案（可選）")
add("sjr_body",
    "Không có file: app dùng **Q1 / Q2 ước tính** từ OpenAlex. Có file: tạp chí được gắn **SJR Q1 (chính thức)**.\n\n1. Mở [trang xếp hạng SCImago]({page}) (hoặc [tải ngay file mới nhất]({download})).\n2. Bấm **Download data** ở góc phải danh sách; trình duyệt lưu file `scimagojr <năm>.csv`.\n3. Kéo file đó vào ô bên dưới.\n\nFile chỉ nằm trên máy này (`data/sjr/`, không đưa lên GitHub): SCImago cần cho phép bằng văn bản trước khi phân phối dữ liệu của họ.",
    "Without a file the app uses an **estimated Q1 / Q2** from OpenAlex. With a file, journals get **SJR Q1 (official)**.\n\n1. Open the [SCImago journal ranking page]({page}) (or [download the latest file now]({download})).\n2. Click **Download data** at the top right of the list; the browser saves `scimagojr <year>.csv`.\n3. Drop that file below.\n\nThe file stays on this computer only (`data/sjr/`, never uploaded to GitHub): SCImago requires written permission to distribute its data.",
    "沒有檔案時，應用程式使用 OpenAlex 的**估計 Q1 / Q2**。有檔案時，期刊會標示 **SJR Q1（官方）**。\n\n1. 開啟 [SCImago 期刊排名頁面]({page})（或[立即下載最新檔案]({download})）。\n2. 按清單右上方的 **Download data**；瀏覽器會儲存 `scimagojr <年份>.csv`。\n3. 將該檔案拖到下方。\n\n檔案只保存在這台電腦（`data/sjr/`，不會上傳到 GitHub）：SCImago 規定散布其資料須事先取得書面許可。")
add("sjr_upload", "File SCImago (.csv)", "SCImago file (.csv)", "SCImago 檔案（.csv）")
add("sjr_loaded", "✅ Đã nạp: **SJR {year}** · {n} tạp chí · `{name}`", "✅ Loaded: **SJR {year}** · {n} journals · `{name}`",
    "✅ 已載入：**SJR {year}** · {n} 本期刊 · `{name}`")
add("sjr_year_unknown", "không rõ năm", "year unknown", "年份不明")
add("sjr_outdated", "Dữ liệu SJR {year} có thể đã cũ: hãy tải file mới ở trang SCImago.",
    "SJR {year} data may be outdated: download the newer file from SCImago.", "SJR {year} 的資料可能已過時：請到 SCImago 下載較新的檔案。")
add("sjr_none", "Chưa có file: đang dùng Q1 / Q2 ước tính từ OpenAlex.", "No file: using the estimated Q1 / Q2 from OpenAlex.",
    "尚無檔案：使用 OpenAlex 的估計 Q1 / Q2。")
add("sjr_bad", "File này không giống file SCImago (cần cột Issn và SJR Best Quartile).",
    "This does not look like a SCImago file (it needs the Issn and SJR Best Quartile columns).",
    "這不像 SCImago 檔案（需要 Issn 與 SJR Best Quartile 欄位）。")
add("sjr_save", "Nạp file", "Load file", "載入檔案")
add("sjr_remove", "Gỡ file", "Remove file", "移除檔案")
add("px_title", "🏛️ Truy cập qua thư viện (tùy chọn)", "🏛️ Library access (optional)", "🏛️ 圖書館存取（可選）")
add("px_body",
    "Dán tiền tố proxy của thư viện trường (EZproxy), vd. `https://ezproxy.truong.edu.vn/login?url=`. Nút **Mở qua thư viện** ở màn 2 sẽ mở DOI qua proxy với tài khoản trường của bạn.",
    "Paste your university library's proxy prefix (EZproxy), e.g. `https://ezproxy.university.edu/login?url=`. The **Open via library** button on screen 2 then opens the DOI through it with your own campus login.",
    "貼上學校圖書館的代理前綴（EZproxy），例如 `https://ezproxy.university.edu/login?url=`。第 2 頁的**透過圖書館開啟**按鈕會以您的校園帳號透過代理開啟 DOI。")
add("px_label", "Tiền tố proxy", "Proxy prefix", "代理前綴")
add("px_save", "Lưu", "Save", "儲存")
add("px_saved", "Đã lưu tiền tố proxy.", "Proxy prefix saved.", "已儲存代理前綴。")
add("px_bad", "Tiền tố phải bắt đầu bằng https:// hoặc http://", "The prefix must start with https:// or http://",
    "前綴必須以 https:// 或 http:// 開頭")

# ---------------------------------------------------------------- Screen 2: viewer (split layout)
add("rd_prev", "Trang trước", "Previous page", "上一頁")
add("rd_next", "Trang sau", "Next page", "下一頁")
add("rd_page_of", "Trang (trên {n})", "Page (of {n})", "頁（共 {n} 頁）")
add("rd_zoom", "Thu phóng", "Zoom", "縮放")
add("rd_search", "Tìm trong PDF", "Search in the PDF", "在 PDF 中搜尋")
add("rd_search_ph", "🔎 Tìm trong PDF, vd: sample size", "🔎 Search the PDF, e.g. sample size", "🔎 搜尋 PDF，例如：sample size")
add("rd_search_none", "Không thấy trong PDF.", "Not found in the PDF.", "PDF 中找不到。")
add("rd_marks_missing", "{n} câu trích của trang này chưa được tô (không tìm thấy nguyên văn).",
    "{n} quotes of this page could not be boxed (exact words not found).", "本頁有 {n} 句引文無法標示（找不到原文）。")
add("rd_drawer", "📝 Chữ của trang này: chọn hoặc dán một câu vào thẻ", "📝 Page text: pick or paste a sentence into the card",
    "📝 本頁文字：挑選或貼上一句加入卡片")
add("rd_drawer_help", "Câu được thêm với trang {page}; nếu có nguyên văn trên trang thì được tô màu và đánh dấu đã kiểm.",
    "The sentence is added with page {page}; when its exact words are on the page it is boxed and marked verified.",
    "句子會標上第 {page} 頁；若頁面上有原文，會被標示並註記為已核對。")
add("rd_pick_sentence", "Chọn một câu của trang", "Pick a sentence of the page", "挑選本頁的一句")
add("rd_paste", "…hoặc dán câu bạn đã sao chép", "…or paste a sentence you copied", "…或貼上您複製的句子")
add("rd_add_to", "Thêm vào", "Add to", "加入")
add("rd_add", "➕ Thêm vào thẻ", "➕ Add to card", "➕ 加入卡片")
add("rd_add_empty", "Hãy chọn hoặc dán một câu.", "Pick or paste a sentence first.", "請先挑選或貼上一句。")
add("rd_note", "Ghi chú bên lề", "Margin note", "旁註")
add("rd_note_ph", "Ý của bạn khi đọc bài này", "Your thoughts while reading this paper", "您閱讀這篇論文時的想法")
add("rd_status_label", "Tình trạng đọc", "Reading status", "閱讀狀態")
add("rd_st_unread", "Chưa đọc", "Unread", "未讀")
add("rd_st_skimmed", "Đọc lướt", "Skimmed", "略讀")
add("rd_st_read", "Đã đọc", "Read", "已讀")

# ---------------------------------------------------------------- UX walk 2026-12-04
add("sc_next_running", "⏳ Đang chạy: {step}…", "⏳ Running: {step}…", "⏳ 執行中：{step}…")
add("sc_wait_draft", "Các model AI miễn phí có thể mất 1–2 phút cho bước này.",
    "Free AI models can take 1–2 minutes for this step.",
    "免費 AI 模型在此步驟可能需要 1–2 分鐘。")
add("sc_queries_used", "Truy vấn đã dùng ({n})", "Queries used ({n})", "使用的查詢（{n}）")
add("next_step_empty_scout", "Chưa có bài nào trong danh sách chọn: trò chuyện với đội agent ở màn 1 và giữ vài bài trước đã.",
    "Your shortlist is empty: chat with the agent team on screen 1 and keep some papers first.",
    "候選清單是空的：請先在第 1 頁與代理團隊聊聊並保留幾篇論文。")
add("next_step_empty_reader", "Chưa đọc bài nào: mở một bài, thêm PDF và bấm Đọc bằng AI trước đã.",
    "No paper read yet: open one, add its PDF and press Read with AI first.",
    "尚未閱讀任何論文：請先開啟一篇、加入 PDF 並按「AI 閱讀」。")
add("rd_proxy_hint", "Mẹo: dán link proxy thư viện trường (EZproxy) trong Cài đặt để có nút \"Mở qua thư viện\" cho bài không có bản mở.",
    "Tip: paste your university library proxy (EZproxy) prefix in Settings to get an \"Open via library\" button for papers with no open copy.",
    "提示：在「設定」貼上學校圖書館代理（EZproxy）前綴，即可為沒有開放版本的論文取得「透過圖書館開啟」按鈕。")
add("ev_llm_try", "Gửi cho {provider} · {model} (lần thử {attempt})", "Sending to {provider} · {model} (attempt {attempt})",
    "傳送至 {provider} · {model}（第 {attempt} 次）")
add("ev_llm_switch", "{provider} không dùng được, chuyển sang nhà cung cấp kế ({err})",
    "{provider} is not available, trying the next provider ({err})", "{provider} 無法使用，改用下一個提供者（{err}）")
add("lr_col_from_abstract", "AI nháp từ abstract, chưa kiểm với PDF", "AI draft from the abstract, not checked against the PDF",
    "AI 依摘要草擬，尚未對照 PDF 核對")

# ---------------------------------------------------------------- UX review 04/12 (FB-75..79)
add("rd_cite_links", "📎 Trích dẫn / Liên kết", "📎 Cite / Links", "📎 引用 / 連結")
# background jobs (issue 1)
add("bg_kind_scout", "Tìm bài", "Scout search", "搜尋論文")
add("bg_kind_draft", "Nháp tóm tắt", "Drafting summaries", "草擬摘要")
add("bg_kind_read", "Đọc bài bằng AI", "AI reading", "AI 閱讀")
add("bg_progress", "{kind}: {done}/{total} · {time}", "{kind}: {done}/{total} · {time}", "{kind}：{done}/{total} · {time}")
add("bg_cancel", "Hủy", "Cancel", "取消")
add("bg_cancel_help", "Dừng sau bước đang chạy (một lần gọi AI đang chạy không cắt ngang được).",
    "Stops after the current step (an AI call that is already running cannot be cut off).",
    "在目前步驟結束後停止（已在執行的 AI 呼叫無法中途中斷）。")
add("bg_cancelling", "Đang hủy… sẽ dừng sau bước hiện tại.", "Cancelling… stops after the current step.",
    "取消中…將在目前步驟結束後停止。")
add("bg_leave_ok", "Bạn có thể sang màn hình khác; việc này vẫn chạy tiếp.",
    "You can open other screens meanwhile; this keeps running.", "您可以先開啟其他畫面；工作會繼續執行。")
add("bg_failed", "Việc chạy nền bị lỗi: {err}", "The background job failed: {err}", "背景工作失敗：{err}")
add("bg_cancelled", "Đã hủy ({done}/{total} xong).", "Cancelled ({done}/{total} done).", "已取消（完成 {done}/{total}）。")
add("bg_interrupted", "Việc bị ngắt vì ứng dụng khởi động lại ({done}/{total} xong). Hãy chạy lại.",
    "Interrupted because the app restarted ({done}/{total} done). Please start it again.",
    "因應用程式重新啟動而中斷（完成 {done}/{total}）。請重新執行。")
add("bg_sidebar", "⏳ {kind}: {done}/{total} · {time}", "⏳ {kind}: {done}/{total} · {time}", "⏳ {kind}：{done}/{total} · {time}")
add("bg_open", "Mở →", "Open →", "開啟 →")
# compact review (issue 2)
add("sc_col_tier", "Hạng", "Tier", "等級")
add("sc_col_year", "Năm", "Year", "年份")
add("sc_col_title", "Tên bài", "Title", "標題")
add("sc_col_journal", "Tạp chí", "Journal", "期刊")
add("sc_col_score", "Điểm", "Score", "分數")
add("sc_keep_btn", "Giữ", "Keep", "保留")   # FB-106: no shortcut letters
add("sc_kept_btn", "✓ Đã giữ · bỏ giữ", "✓ Kept · undo", "✓ 已保留 · 取消")
add("sc_keep_help", "Giữ bài này rồi đóng cửa sổ; hàng của bài sẽ mờ đi.", "Keep this paper and close the window; its row is greyed out.",
    "保留這篇並關閉視窗；該列會變淡。")
add("sc_next_btn", "Bài kế (N)", "Next (N)", "下一篇 (N)")
add("sc_show_more", "Hiện thêm {n} bài", "Show the next {n}", "再顯示 {n} 篇")
add("sc_no_draft_yet", "Chưa có nháp Motivation / RQ cho bài này: bấm \"Nháp thêm\" bên trái, hoặc đọc abstract.",
    "No Motivation / RQ draft for this paper yet: press \"Draft the next\" on the left, or read the abstract.",
    "此論文尚無動機／研究問題草稿：請按左側「草擬其餘」，或閱讀摘要。")
add("sc_draft_more", "✨ Nháp thêm {n} bài", "✨ Draft the next {n}", "✨ 草擬其餘 {n} 篇")
add("sc_draft_more_help", "AI nháp Motivation / RQ một dòng từ abstract cho các bài chưa có (chạy nền, ~1 phút).",
    "AI drafts a one-line Motivation / RQ from the abstract for the papers without one (runs in the background, ~1 minute).",
    "AI 依摘要為尚無草稿的論文草擬一行動機／研究問題（背景執行，約 1 分鐘）。")
add("rd_read_all", "📚 Đọc tất cả bài có PDF chưa đọc ({n})", "📚 Read all unread PDFs ({n})", "📚 閱讀所有未讀 PDF（{n}）")
add("rd_read_all_help", "AI đọc lần lượt từng bài trong nền (~3 phút/bài với model miễn phí). Bạn vẫn dùng app bình thường.",
    "AI reads the papers one by one in the background (~3 min per paper with free models). You can keep using the app.",
    "AI 在背景逐篇閱讀（免費模型約每篇 3 分鐘）。您可繼續使用應用程式。")
add("rd_busy", "Đang có một lượt AI đọc chạy nền.", "An AI read is already running in the background.",
    "已有一個 AI 閱讀在背景執行。")
add("ev_rd_item_done", "✅ {paper}: {n} mục, {ok} trích dẫn khớp PDF", "✅ {paper}: {n} fields, {ok} quotes matched in the PDF", "✅ {paper}：{n} 個欄位，{ok} 則引文與 PDF 相符")
add("ev_rd_item_failed", "❌ {paper}: {err}", "❌ {paper}: {err}", "❌ {paper}：{err}")
# weak-gap actions (issue 5)
add("lr_weak_next", "Một khoảng trống mạnh cần ít nhất 2 bài cùng nói điều này. Bước tiếp theo:",
    "A strong gap needs at least 2 papers that say this. Next step:", "強的研究缺口至少需要 2 篇論文指出同一點。下一步：")
add("lr_weak_other", "1. Xem hạn chế của các bài chính khác", "1. Browse other key papers' limitations", "1. 瀏覽其他關鍵論文的限制")
add("lr_weak_other_help", "Danh sách 'Gợi ý khoảng trống' phía trên chỉ còn trích dẫn của các bài khác; tick rồi bấm 'Thêm vào thẻ'.",
    "The gap leads list above then shows only the other papers' quotes; tick some, then press 'Add to card'.",
    "上方的缺口線索只顯示其他論文的引文；勾選後按「加入卡片」。")
add("lr_weak_other_toast", "Đã lọc 'Gợi ý khoảng trống' ở phía trên: chỉ các bài khác.",
    "Gap leads above now show only the other papers.", "上方缺口線索現在只顯示其他論文。")
add("lr_weak_citing", "2. Xem các bài trích dẫn bài này", "2. Check citing papers", "2. 查看引用此論文的文章")
add("lr_weak_citing_help", "OpenAlex: các bài (hạng 2 trở lên) đã trích dẫn bài này, nhiều trích dẫn nhất trước. Một lần gọi, không dùng AI.",
    "OpenAlex: papers (Tier 2+) that cite this one, most cited first. One call, no AI.",
    "OpenAlex：引用此論文的文章（第 2 級以上），被引次數多者優先。一次呼叫，不用 AI。")
add("lr_citing_none", "Chưa thấy bài hạng 2 trở lên nào trích dẫn bài này.", "No Tier 2+ paper cites this one yet.",
    "尚無第 2 級以上的論文引用此文。")
add("lr_weak_scout", "3. Tìm bài theo cụm từ này", "3. Scout this phrase", "3. 以此詞組搜尋")
add("lr_weak_scout_help", "Mở màn 1 với chủ đề: {topic}", "Opens Screen 1 with the topic: {topic}", "開啟畫面 1，主題：{topic}")
add("lr_filter_on", "Đang chỉ hiện trích dẫn của các bài khác (cho thẻ #{card}).",
    "Showing only the other papers' quotes (for card #{card}).", "僅顯示其他論文的引文（卡片 #{card}）。")
add("lr_filter_off", "Hiện tất cả", "Show all", "顯示全部")
add("lr_add_to_card", "➕ Thêm {n} trích dẫn vào thẻ #{card}", "➕ Add {n} quotes to card #{card}", "➕ 將 {n} 則引文加入卡片 #{card}")
# OA fallback (issue 4)
add("rd_oa_try", "Có bản truy cập mở hợp pháp: app thử kho lưu trữ (repository) trước, rồi trang nhà xuất bản.",
    "A legal open-access copy exists: the app tries repositories first, then the publisher.",
    "有合法的開放取用版本：先嘗試典藏庫，再嘗試出版社。")
add("rd_blocked", "Nhà xuất bản không cho app tự tải file. Chỉ cần 2 bước:",
    "The publisher does not let the app download it. Two quick steps:", "出版社不允許程式自動下載。只需兩步：")
add("rd_blocked_help", "Mã lỗi kỹ thuật: {error}. Nhiều nhà xuất bản chặn tải tự động nhưng vẫn mở được trong trình duyệt của bạn.",
    "Technical code: {error}. Many publishers block scripts but open fine in your own browser.",
    "技術代碼：{error}。許多出版社封鎖程式下載，但在您的瀏覽器中可正常開啟。")
add("rd_open_browser", "1. Mở PDF trong trình duyệt", "1. Open PDF in browser", "1. 在瀏覽器開啟 PDF")
add("rd_drop_pdf", "2. Thả file PDF đã lưu vào đây", "2. Drop the saved PDF here", "2. 將已儲存的 PDF 拖放到這裡")
add("lr_filter_empty", "Chưa có bài chính nào khác được đọc nên chưa có hạn chế để so. Hãy đọc thêm 1 bài ở màn 2 (hoặc dùng nút 2 / 3 trong thẻ).",
    "No other key paper has been read yet, so there are no other limitations to compare. Read one more paper on Screen 2 (or use button 2 / 3 on the card).",
    "尚未閱讀其他關鍵論文，因此沒有可比較的限制。請在畫面 2 再讀一篇（或使用卡片上的按鈕 2／3）。")
add("lr_filter_read", "→ Mở màn 2. Đọc bài chính", "→ Open 2. Key Paper Reader", "→ 開啟 2. 關鍵論文閱讀")
# stable extraction (04/12 stability review)
add("rd_repaired", "§ Đã kiểm p.{page} (sửa nhẹ)", "§ Verified p.{page} (repaired)", "§ 已核對 第 {page} 頁（已修正）")
add("rd_likely", "🟠 Có lẽ p.{page} – hãy xác nhận", "🟠 Likely p.{page} – confirm", "🟠 可能在第 {page} 頁 – 請確認")
add("rd_reextract_help", "Hỏi lại AI (tốn lượt miễn phí; kết quả có thể khác). Bản đọc cũ vẫn được lưu.",
    "Asks the AI again (uses free quota; results may differ). The earlier read stays saved.",
    "再次詢問 AI（消耗免費額度；結果可能不同）。先前的閱讀結果仍會保留。")
add("rd_model", "model: {model}", "model: {model}", "模型：{model}")
add("ev_rd_item_cached", "♻️ {paper}: lấy từ bản đã đọc ({model}), không gọi AI",
    "♻️ {paper}: loaded from the saved read ({model}), no AI call", "♻️ {paper}：載入已儲存的閱讀結果（{model}），未呼叫 AI")

# citation map after the snowball round (KG review 04/12, option 3)
add("sc_map_title", "🕸️ Bản đồ trích dẫn ({n} bài)", "🕸️ Citation map ({n} papers)", "🕸️ 引用地圖（{n} 篇）")
add("sc_map_help", "Chấm đậm = bài bạn đã chọn; chấm nhạt = bài Hạng 1–2 liên kết với chúng (trích dẫn hoặc được trích dẫn). "
    "Trục ngang là năm. Bấm một chấm nhạt để mở thẻ của bài đó.",
    "Dark dots = your picks; light dots = Tier 1–2 papers linked to them (citing or cited). "
    "The horizontal axis is the year. Click a light dot to open its card.",
    "深色點＝您選的論文；淺色點＝與之相連的第 1–2 級期刊論文（引用或被引用）。橫軸為年份。點擊淺色點可開啟該論文卡片。")
add("sc_map_seeds", "Bài bạn chọn", "Your picks", "您選的論文")
add("sc_map_neigh", "Bài Hạng 1–2 liên kết", "Linked Tier 1–2 papers", "相連的第 1–2 級論文")
add("sc_map_alt", "Bản đồ trích dẫn: {s} bài bạn chọn và {n} bài Hạng 1–2 liên kết, xếp theo năm",
    "Citation map: {s} picks and {n} linked Tier 1–2 papers, laid out by year",
    "引用地圖：{s} 篇所選論文與 {n} 篇相連的第 1–2 級論文，依年份排列")
add("sc_map_empty", "Chưa có bài Hạng 1–2 nào liên kết với các bài bạn chọn, nên chưa có bản đồ.",
    "No Tier 1–2 paper is linked to your picks yet, so there is no map.",
    "目前沒有與您所選論文相連的第 1–2 級論文，因此沒有地圖。")
add("sc_map_seed_clicked", "Đây là bài bạn đã chọn ở vòng trước.", "This is one of your picks from the first round.",
    "這是您在第一輪選的論文。")

# hypothesis lookup on Screen 3 (KG review 04/12, option 4): pick X and Y, no typing
add("lr_hyp_title", "Tra cứu giả thuyết đã kiểm định", "Tested-hypothesis lookup", "已檢驗假設查詢")
add("lr_hyp_help", "Chọn biến X rồi biến Y. Danh sách chỉ có các khái niệm xuất hiện trong giả thuyết của bài chính; "
    "danh sách Y chỉ còn các khái niệm đã được kiểm định cùng X.",
    "Pick X, then Y. The lists only hold constructs that appear in the key papers' hypotheses; "
    "the Y list keeps only the constructs tested with the chosen X.",
    "先選 X，再選 Y。清單只列出關鍵論文假設中出現的構念；Y 清單只保留與所選 X 一起檢驗過的構念。")
add("lr_hyp_x", "Biến X (nguyên nhân)", "X (cause)", "X（因）")
add("lr_hyp_y", "Biến Y (kết quả)", "Y (outcome)", "Y（果）")
add("lr_hyp_any", "(bất kỳ)", "(any)", "（任何）")
add("lr_hyp_opt", "{name} ({n} bài)", "{name} ({n} papers)", "{name}（{n} 篇）")
add("lr_hyp_pick", "Chọn X, Y hoặc cả hai để xem các giả thuyết.", "Pick X, Y or both to see the hypotheses.",
    "選擇 X、Y 或兩者以查看假設。")
add("lr_hyp_none", "Chưa có bài chính nào kiểm định {x} → {y}.", "No key paper has tested {x} → {y} yet.",
    "尚無關鍵論文檢驗過 {x} → {y}。")
add("lr_hyp_found", "{n} giả thuyết đã kiểm định", "{n} tested hypotheses", "{n} 個已檢驗假設")
add("lr_hyp_empty", "Chưa có giả thuyết nào ghi rõ X và Y. Hãy đọc bài chính bằng AI ở màn 2.",
    "No hypothesis with an X and a Y yet. Read key papers with the AI on screen 2.",
    "尚無標明 X 與 Y 的假設。請在第 2 個畫面用 AI 閱讀關鍵論文。")
add("lr_hyp_old", "{n} giả thuyết được đọc trước khi app ghi X và Y: bấm Đọc lại ở màn 2 để đưa chúng vào.",
    "{n} hypotheses were read before X and Y were recorded: Re-extract those papers on screen 2 to include them.",
    "有 {n} 個假設是在記錄 X 與 Y 之前讀取的：請在第 2 個畫面重新擷取這些論文以納入。")

# ---------------------------------------------------------------- FB-95 / FB-96: idea box + agent team chat (05/12)
# Labels and neutral log lines (ev_*). The persona chat lines (chat_*) are in the block after this one.
add("sc_caption",
    "Kể ý tưởng của bạn bằng lời thường: đội agent LangGraph (Alvin, MiMi, Leo, Bella) bắt xu hướng, tìm trên OpenAlex, xếp hạng theo hạng tạp chí, rồi dừng để bạn chọn bài.",
    "Describe your idea in plain words: a LangGraph agent team (Alvin, MiMi, Leo, Bella) checks the trend, searches OpenAlex, ranks by journal tier, then stops for you to pick papers.",
    "用自己的話描述想法：LangGraph 代理團隊（Alvin、MiMi、Leo、Bella）檢查趨勢、搜尋 OpenAlex、依期刊等級排序，然後停下來讓您挑選論文。")
add("help_page_scout",
    "**1. Tìm & chọn bài**\n\n- Viết **ý tưởng** của bạn (3–200 chữ, tiếng Việt cũng được) rồi bấm **Trò chuyện nào!**.\n- Đội agent (LangGraph, Alvin điều phối): **Alvin** hiểu ý tưởng (AI) → **MiMi** kiểm tra xu hướng (số bài theo năm trên OpenAlex, tin tức GDELT) → **Leo** tìm trên OpenAlex (nới truy vấn một lần nếu quá ít bài) → **Bella** xếp hạng theo hạng tạp chí + tóm tắt 1 dòng Motivation / RQ → **dừng chờ bạn duyệt** → (tùy chọn) snowball → lưu.\n- Khoảng năm và hạng tạp chí tối thiểu nằm trong **Tùy chọn tìm kiếm**.\n- Đóng cửa sổ chat không dừng việc tìm; đóng app giữa chừng vẫn tiếp tục được.",
    "**1. Scout & Shortlist**\n\n- Write your **idea** (3–200 words, any language) and press **Let's chat!**.\n- The agent team (LangGraph, Alvin coordinates): **Alvin** understands the idea (AI) → **MiMi** checks the trend (papers per year on OpenAlex, GDELT news) → **Leo** searches OpenAlex (broadens once when too few papers) → **Bella** ranks by journal tier + one-line Motivation / RQ → **stops for your review** → (optional) snowball → save.\n- Year range and minimum journal tier are under **Search options**.\n- Closing the chat does not stop the search; closing the app mid-way, you can resume.",
    "**1. 搜尋與篩選**\n\n- 寫下您的**想法**（3–200 字，任何語言皆可），按 **來聊聊吧！**。\n- 代理團隊（LangGraph，由 Alvin 協調）：**Alvin** 理解想法（AI）→ **MiMi** 檢查趨勢（OpenAlex 每年論文數、GDELT 新聞）→ **Leo** 搜尋 OpenAlex（論文太少時放寬一次）→ **Bella** 依期刊等級排序並寫一行動機／研究問題 → **停下等您審閱** →（可選）滾雪球 → 儲存。\n- 年份範圍與最低期刊等級在**搜尋選項**中。\n- 關閉聊天視窗不會停止搜尋；中途關閉應用程式也可繼續。")
add("sc_run", "💬 Trò chuyện nào!", "💬 Let's chat!", "💬 來聊聊吧！")
add("sc_idea_title", "Trò chuyện tìm ý tưởng cùng AI agent", "Chat with the AI agents about your idea", "與 AI 代理聊聊您的想法")
add("sc_idea_help",
    "Viết điều bạn quan sát hoặc quan tâm, bằng lời của bạn (3–200 chữ). Không cần thuật ngữ: Alvin sẽ đổi ý tưởng thành các khái niệm học thuật tiếng Anh và truy vấn OpenAlex.",
    "Write what you observed or care about, in your own words (3–200 words). No jargon needed: Alvin turns the idea into English academic concepts and OpenAlex queries.",
    "用您自己的話寫下觀察或關心的事（3–200 字）。不需要術語：Alvin 會把想法轉成英文學術概念與 OpenAlex 查詢。")
add("sc_idea_ph",
    "vd: Tôi thấy nhiều người trẻ không tích cực làm việc nhưng cũng không nghỉ việc; tôi muốn hiểu động lực của họ.",
    "e.g. Many young employees neither work hard nor quit; I want to understand what drives them.",
    "例如：很多年輕員工既不積極工作也不離職，我想了解他們的動機。")
add("sc_idea_words", "{n} / {max} chữ", "{n} / {max} words", "{n} / {max} 字")
add("sc_idea_too_short", "Hãy viết ý tưởng dài hơn một chút (ít nhất {min} chữ).",
    "Please write a little more (at least {min} words).", "請再多寫一點（至少 {min} 字）。")
add("sc_idea_too_long", "Ý tưởng dài quá {max} chữ: hãy rút gọn lại.", "The idea is longer than {max} words: please shorten it.",
    "想法超過 {max} 字：請縮短。")
add("sc_example_1", "Câu lệnh phức tạp", "Complex prompt", "複雜指令")   # FB-98
add("sc_example_2", "Câu lệnh cơ bản", "Basic prompt", "基本指令")
add("sc_example_1_text",
    "Tôi thấy hiện nay có một số người trẻ họ không tích cực làm việc nhưng cũng không nghỉ việc, tôi muốn tìm hiểu sâu hơn về động lực của họ.",
    "I see young employees who neither work actively nor quit their jobs; I want to understand their motivation more deeply.",
    "我發現有些年輕人工作不積極但也不離職，我想更深入了解他們的動機。")
add("sc_example_2_text", "Tôi quan tâm đến việc áp dụng AI cho bán hàng online.",
    "I am interested in using AI for online selling.", "我對將 AI 應用於線上銷售感興趣。")
add("sc_team_title", "Đội agent của bạn", "Your agent team", "您的代理團隊")
add("sc_you", "Bạn", "You", "你")
add("sc_role_alvin", "Điều phối", "Coordinator", "協調者")
add("sc_role_mimi", "Săn xu hướng", "Trend finder", "趨勢獵人")
add("sc_role_leo", "Thủ thư", "Librarian", "圖書館員")
add("sc_role_bella", "Xếp hạng", "Ranker", "排名專家")
add("sc_role_user", "Nhà nghiên cứu", "Researcher", "研究者")
add("sc_does_alvin", "Hiểu ý tưởng, chia việc, hỏi bạn chọn bài", "Reads your idea, hands out the work, asks you to pick",
    "理解想法、分派工作、請您挑選")
add("sc_does_mimi", "Hiện tượng có thật và đang tăng không?", "Is the phenomenon real and growing?", "這個現象真實且在成長嗎？")
add("sc_does_leo", "Tìm bài trên OpenAlex", "Searches OpenAlex", "搜尋 OpenAlex")
add("sc_does_bella", "Xếp hạng theo hạng tạp chí", "Ranks by journal tier", "依期刊等級排序")
add("sc_options", "Thiết lập tìm kiếm", "Search settings", "搜尋設定")   # FB-99
add("sc_no_llm_idea",
    "Chưa có khóa AI: các agent vẫn chạy nhưng tìm theo đúng chữ trong ý tưởng (nên viết bằng tiếng Anh), không có tóm tắt Motivation / RQ.",
    "No AI key: the agents still run but search the words of your idea as they are (write it in English), no Motivation / RQ drafts.",
    "尚無 AI 金鑰：代理仍會執行，但直接以想法中的字詞搜尋（建議用英文），且沒有動機／研究問題草稿。")
add("sc_chat_title", "Trò chuyện cùng Research EZ Scout Team", "Chat with the Research EZ Scout Team", "與 Research EZ Scout Team 聊天")   # FB-103
add("sc_chat_typing", "{name} đang gõ…", "{name} is typing…", "{name} 正在輸入…")
add("sc_chat_see", "Xem {n} bài đề xuất", "See the {n} papers", "查看 {n} 篇推薦論文")
add("sc_chat_close", "Đóng", "Close", "關閉")
add("sc_chat_cancel", "Dừng", "Stop", "停止")
add("sc_chat_leave_ok", "Bạn có thể đóng cửa sổ này: các agent vẫn làm tiếp.",
    "You can close this window: the agents keep working.", "您可以關閉此視窗：代理會繼續工作。")
add("sc_chat_replay", "Xem lại cuộc trò chuyện", "Replay the chat", "重看對話")
add("sc_layer_intake", "Context · Router", "Context · Router", "Context · Router")
add("sc_layer_trend_finder", "Harness · công cụ", "Harness · tools", "Harness · 工具")
add("sc_layer_search_openalex", "Loop · dừng sau 1 lần thử lại", "Loop · stops after 1 retry", "Loop · 重試 1 次後停止")
add("sc_layer_score_and_draft", "Context · 10 abstract", "Context · 10 abstracts", "Context · 10 篇摘要")
add("sc_layer_human_review", "Harness · bạn duyệt", "Harness · your approval", "Harness · 您的核准")
add("sc_node_intake", "Alvin đọc ý tưởng", "Alvin reads the idea", "Alvin 閱讀想法")
add("sc_node_coordinator", "Alvin điều phối", "Alvin coordinates", "Alvin 協調")
add("sc_node_trend_finder", "MiMi bắt xu hướng", "MiMi checks the trend", "MiMi 檢查趨勢")
add("ev_sc_idea_received", "Nhận ý tưởng ({words} chữ)", "Idea received ({words} words)", "收到想法（{words} 字）")
add("ev_sc_intake_done", "Đề tài: {title} · khái niệm: {concepts} · {n_queries} truy vấn",
    "Topic: {title} · concepts: {concepts} · {n_queries} queries", "主題：{title} · 概念：{concepts} · {n_queries} 個查詢")
add("ev_sc_intake_fallback", "Không dùng AI: tìm theo chính chữ trong ý tưởng", "No AI: searching the words of the idea",
    "未使用 AI：直接以想法中的字詞搜尋")
add("ev_sc_hand_off", "Alvin giao việc cho {to}", "Alvin hands over to {to}", "Alvin 把工作交給 {to}")
add("ev_sc_hand_off_broaden", "Chỉ {n} bài đạt hạng: Leo nới truy vấn", "Only {n} papers pass the tier: Leo broadens the queries",
    "只有 {n} 篇符合等級：Leo 放寬查詢")
add("ev_sc_ask_user", "Vòng {round}: {n} bài chờ bạn chọn ({t1} bài Hạng 1)", "Round {round}: {n} papers wait for you ({t1} Tier 1)",
    "第 {round} 輪：{n} 篇等您挑選（{t1} 篇第 1 級）")
add("ev_sc_wrap_up", "Alvin lưu {n} bài đã chọn", "Alvin saves the {n} picks", "Alvin 儲存 {n} 篇選擇")
add("ev_sc_trend_papers", "OpenAlex: {term} có {n0} bài năm {y0}, {n1} bài năm {y1} ({growth:+d}%)",
    "OpenAlex: {term} had {n0} papers in {y0}, {n1} in {y1} ({growth:+d}%)", "OpenAlex：{term} 在 {y0} 年 {n0} 篇，{y1} 年 {n1} 篇（{growth:+d}%）")
add("ev_sc_trend_papers_new", "OpenAlex: {term} là chủ đề mới ({n1} bài năm {y1}, {total} bài tổng)",
    "OpenAlex: {term} is a new topic ({n1} papers in {y1}, {total} in all)", "OpenAlex：{term} 是新主題（{y1} 年 {n1} 篇，共 {total} 篇）")
add("ev_sc_trend_papers_emerged", "OpenAlex: {term} mới nổi lên: {n0} bài năm {y0}, {n1} bài năm {y1}",
    "OpenAlex: {term} has emerged: {n0} papers in {y0}, {n1} in {y1}", "OpenAlex：{term} 是新興主題：{y0} 年 {n0} 篇，{y1} 年 {n1} 篇")
add("ev_sc_trend_papers_skip", "Không đếm được số bài theo năm", "Could not count papers per year", "無法統計每年論文數")
add("ev_sc_trend_level_rising", "Xu hướng: đang tăng", "Trend: rising", "趨勢：上升")
add("ev_sc_trend_level_steady", "Xu hướng: ổn định", "Trend: steady", "趨勢：穩定")
add("ev_sc_trend_level_falling", "Xu hướng: đang giảm", "Trend: falling", "趨勢：下降")
add("ev_sc_trend_level_new", "Xu hướng: chủ đề mới, còn ít bài", "Trend: new topic, few papers yet", "趨勢：新主題，論文仍少")
add("ev_sc_trend_news", "Tin tức (GDELT, 12 tháng): {change:+d}%, cao nhất {peak}",
    "News (GDELT, 12 months): {change:+d}%, peak {peak}", "新聞（GDELT，12 個月）：{change:+d}%，高峰 {peak}")
add("ev_sc_trend_news_flat", "Tin tức (GDELT): cao nhất {peak}", "News (GDELT): peak {peak}", "新聞（GDELT）：高峰 {peak}")
add("ev_sc_trend_news_skip", "Bỏ qua tin tức (GDELT không trả lời)", "News skipped (GDELT did not answer)", "略過新聞（GDELT 未回應）")
add("ev_sc_trend_web", "Web (Tavily): {n} nguồn: {titles}", "Web (Tavily): {n} sources: {titles}", "網路（Tavily）：{n} 個來源：{titles}")
add("ev_sc_trend_web_skip", "Bỏ qua tìm web (chưa có khóa Tavily)", "Web search skipped (no Tavily key)", "略過網路搜尋（尚無 Tavily 金鑰）")
add("ev_sc_search_broaden", "Tìm lại với {n} truy vấn rộng hơn", "Searching again with {n} broader queries", "以 {n} 個較寬的查詢重新搜尋")
add("ev_sc_rank_done", "Xếp hạng {n} bài: {t1} Hạng 1, {t2} Hạng 2, {t3} Hạng 3", "Ranked {n} papers: {t1} Tier 1, {t2} Tier 2, {t3} Tier 3",
    "已排序 {n} 篇：第 1 級 {t1}、第 2 級 {t2}、第 3 級 {t3}")

# Persona chat lines (FB-96), written by Han's external AI from exports/prompt_scout_chat_persona_lines.md,
# placeholders checked against the event params; the speaker of each key is fixed by AGENT_OF.
add("chat_sc_intake_done",
    "Mình chỉ gửi đúng ý tưởng của bạn làm Context: chủ đề {title}, khái niệm {concepts}, kèm {n_queries} truy vấn.",
    "I passed only your idea as Context: topic {title}, concepts {concepts}, and {n_queries} search queries ready.",
    "我只把你的想法放進 Context：主題定為 {title}，概念為 {concepts}，並整理了 {n_queries} 組檢索式。")
add("chat_sc_intake_fallback",
    "Hiện chưa có AI hỗ trợ, nên mình sẽ dùng nguyên từ khóa từ ý tưởng của bạn để tìm nhé.",
    "No AI is available right now, so I will search using the exact words from your idea.",
    "目前沒有可用的 AI，我就直接用你原本的想法關鍵字來搜尋囉。")
add("chat_sc_queries_user",
    "Mình đã nhận {n} truy vấn bạn soạn và sẽ giữ nguyên để cả nhóm bắt đầu tìm bài.",
    "Got it, I will run the {n} queries you provided as-is for the team.",
    "收到，我會直接採用你提供的 {n} 組檢索式來啟動搜尋。")
add("chat_sc_hand_off_mimi",
    "Theo quy tắc Router cố định không cần AI, đến lượt @{to}: xem giúp mình {term} có đang tăng trưởng không nhé.",
    "By our fixed Router rule with no AI call, @{to} is up next: please check if {term} is truly growing.",
    "依固定 Router 規則（免呼叫 AI），交給 @{to}：幫我看看 {term} 是否正在成長。")
add("chat_sc_hand_off_leo",
    "Đến lượt @{to} nhé: nhờ cậu dùng {n} truy vấn này để tìm bài về {term} trên OpenAlex.",
    "Over to you, @{to}: please search OpenAlex for {term} using these {n} queries.",
    "換 @{to} 上場囉：麻煩用這 {n} 組檢索式，在 OpenAlex 搜尋 {term}。")
add("chat_sc_hand_off_bella",
    "Nhờ @{to} xếp hạng giúp mình {n} bài vừa tìm được theo thứ hạng tạp chí nhé.",
    "@{to}, could you rank these {n} papers by journal tier for us?",
    "@{to}，麻煩你依期刊等級幫這 {n} 篇論文排序。")
add("chat_sc_hand_off_leo_snow",
    "@{to} ơi, nhờ cậu chạy snowball lần theo trích dẫn từ {n} bài bạn vừa giữ nhé.",
    "@{to}, please run a snowball search following citations from the {n} papers you kept.",
    "@{to}，麻煩從你保留的這 {n} 篇論文出發，幫我做引用 snowball。")
add("chat_sc_hand_off_broaden",
    "Chỉ có {n} bài đạt hạng tạp chí. Theo điều kiện dừng Loop, @{to} được thử mở rộng thêm đúng một lần rồi dừng nhé.",
    "Only {n} papers met the journal tier. Our Loop gives @{to} one broader retry, then stops.",
    "只有 {n} 篇符合期刊等級。依 Loop 停止條件，@{to} 再放寬重找一次就停。")
add("chat_sc_ask_user",
    "Vòng {round} đã xong với {n} bài ({t1} bài Tier 1). Nhờ lớp bảo vệ Harness, chưa gì được lưu cho đến khi bạn chọn giữ.",
    "Round {round} has {n} papers ready, including {t1} in Tier 1. Under our Harness, nothing saves until you approve your picks.",
    "第 {round} 輪備妥 {n} 篇（含 {t1} 篇 Tier 1）。在 Harness 把關下，等你勾選核准才會存檔。")
add("chat_sc_wrap_up",
    "Tuyệt, mình đang lưu {n} bài bạn đã chọn vào danh sách rút gọn.",
    "Great, I am saving the {n} papers you kept to your shortlist.",
    "好的，我正在把你保留的 {n} 篇論文存入候選清單。")
add("chat_sc_saved",
    "Đã lưu {n} bài vào danh sách rồi nhé! Bạn sang bước đọc bài để kiểm chứng chi tiết từng bài nha 🐨",
    "All {n} papers are saved in your shortlist! Ready for you to dive in on Screen 2 🐨",
    "這 {n} 篇已存進清單！接下來就到下個畫面精讀吧 🐨")
add("chat_sc_trend_papers",
    "Số thật từ công cụ OpenAlex trong Harness, không do AI đoán! {term} từ {n0} bài ({y0}) sang {n1} ({y1}), biến động {growth:+d}% 🐱",
    "Real counts from my OpenAlex tool in Harness, not AI guesses! {term} moved from {n0} papers ({y0}) to {n1} ({y1}), {growth:+d}% 🐱",
    "數字來自 Harness 的 OpenAlex 工具，絕非 AI 猜測！{term} 從 {y0} 年 {n0} 篇到 {y1} 年 {n1} 篇（{growth:+d}%）🐱")
add("chat_sc_trend_papers_new",
    "Ồ, {term} còn mới tinh luôn: năm {y1} mới có {n1} bài, tổng cộng {total} bài trên OpenAlex! 🐱",
    "Ooh, {term} is brand new: just {n1} papers in {y1}, and {total} in total on OpenAlex! 🐱",
    "哇，{term} 是個全新主題：{y1} 年只有 {n1} 篇，OpenAlex 總計 {total} 篇！🐱")
add("chat_sc_trend_papers_emerged",
    "{term} vừa mới bật lên đó: năm {y0} chỉ có {n0} bài nhưng năm {y1} đã lên {n1} bài rồi! 🐱",
    "{term} just popped onto the map: only {n0} papers in {y0}, then {n1} in {y1}! 🐱",
    "{term} 剛冒出頭呢：{y0} 年僅 {n0} 篇，{y1} 年就跳到 {n1} 篇了！🐱")
add("chat_sc_trend_papers_skip",
    "Tiếc quá, lần này mình chưa đếm được số bài theo năm trên OpenAlex.",
    "Darn, I could not fetch the yearly paper counts from OpenAlex this time.",
    "可惜，這次沒辦法從 OpenAlex 統計到各年論文數。")
add("chat_sc_trend_level_rising",
    "Chốt xu hướng: nghiên cứu về {term} đang đi lên rõ rệt luôn! 📈",
    "Verdict: academic interest in {term} is clearly on the rise! 📈",
    "結論：{term} 的研究熱度正在明顯攀升！📈")
add("chat_sc_trend_level_steady",
    "Chốt xu hướng: lượng nghiên cứu về {term} đang giữ nhịp ổn định.",
    "Verdict: research volume on {term} is holding nice and steady.",
    "結論：{term} 的研究量維持穩定步調。")
add("chat_sc_trend_level_falling",
    "Chốt xu hướng: {term} đang giảm nhiệt, có thể đã bão hòa nên bạn thử tìm góc tiếp cận mới nhé.",
    "Verdict: {term} is cooling down, likely mature, so look for a fresh angle.",
    "結論：{term} 熱度正在下降，可能趨於成熟，建議找個新切入點。")
add("chat_sc_trend_level_new",
    "Chốt xu hướng: {term} còn mới và nhỏ; nhiều đất để đóng góp, nhưng nền bài tham khảo sẽ ít hơn.",
    "Verdict: {term} is new and small; great room to contribute, just fewer papers to build on.",
    "結論：{term} 又新又小眾，很有發揮空間，但可參考的基礎文獻較少。")
add("chat_sc_trend_news",
    "Trên GDELT, tin tức về {term} 12 tháng qua biến động {change:+d}%, đạt đỉnh vào tháng {peak}.",
    "On GDELT, news coverage of {term} shifted {change:+d}% over the past 12 months, peaking in {peak}.",
    "GDELT 顯示過去 12 個月 {term} 新聞量變動 {change:+d}%，高峰落在 {peak}。")
add("chat_sc_trend_news_flat",
    "Tin tức GDELT về {term} khá đi ngang, chỉ nhỉnh nhất vào tháng {peak}.",
    "GDELT news for {term} stayed fairly flat, with its highest month in {peak}.",
    "GDELT 上 {term} 的新聞趨勢大致持平，最高峰在 {peak}。")
add("chat_sc_trend_news_skip",
    "Nguồn tin GDELT không phản hồi, nên mình xin phép bỏ qua bước này nhé.",
    "GDELT did not respond just now, so I am skipping the news check.",
    "GDELT 沒有回應，這步我就先跳過囉。")
add("chat_sc_trend_web",
    "Mình lục được {n} nguồn web qua Tavily nè, bạn mở đọc trong lúc chờ nhé:",
    "I spotted {n} web sources via Tavily, open them while you wait:",
    "我用 Tavily 挖到 {n} 則網頁來源，等待時可以點開看看：")
add("chat_sc_trend_web_skip",
    "Chưa có khóa Tavily nên mình chỉ dựa vào số bài OpenAlex, chưa có số liệu hay báo cáo ngành trên web. Bạn thêm khóa miễn phí ở Cài đặt nhé!",
    "No Tavily key yet, so I only have OpenAlex paper counts, no web statistics or industry reports. Add a free key in Settings!",
    "尚未設定 Tavily 金鑰，我只能依 OpenAlex 論文數，沒有網路統計或產業報告。到「設定」加入免費金鑰吧！")
add("chat_sc_search_broaden",
    "Mình sẽ mở rộng tìm lại với {n} truy vấn trên OpenAlex. Đúng quy tắc Loop: thử thêm một lần duy nhất rồi dừng 🐧",
    "Broadening the OpenAlex search with {n} queries. Strict Loop rule: one retry, then I stop 🐧",
    "我換 {n} 組較寬的檢索式重找一次。嚴守 Loop 規則：只重試這一次就停 🐧")
add("chat_sc_search_done",
    "Xong gọn gàng trên OpenAlex: {returned} kết quả, lọc trùng còn {unique} bài, {after_tier} bài đạt hạng tạp chí, mình trình {shown} bài 🐧",
    "Clean OpenAlex sweep: {returned} hits, {unique} unique papers, {after_tier} pass the journal tier, and {shown} ready to show 🐧",
    "OpenAlex 整理完畢：{returned} 筆去除重複剩 {unique} 篇。{after_tier} 篇符合期刊等級，先呈上 {shown} 篇 🐧")
add("chat_sc_abstracts_filled",
    "Mình vừa bổ sung thêm {found} abstract bị thiếu từ Crossref cho đủ bộ rồi nhé!",
    "I just filled in {found} missing abstracts from Crossref so nothing is left blank!",
    "我剛從 Crossref 補齊了 {found} 篇缺少的 abstract，資料更完整囉！")
add("chat_sc_drafts_done",
    "Mình chỉ đưa phần abstract vào Context để AI không bịa: đã phác thảo Motivation và RQ cho {n}/{of} bài! 🐝",
    "I sent only each abstract as Context to keep things grounded, drafting Motivation and RQ for {n} of {of} papers! 🐝",
    "我只把 abstract 放進 Context 確保有憑有據。已為 {n}/{of} 篇完成 Motivation 與 RQ 草稿！🐝")
add("chat_sc_drafts_failed",
    "AI tạm thời chưa viết nháp được ({err}), nhưng bạn vẫn có thể tự duyệt danh sách bài bình thường nhé.",
    "The AI could not draft summaries right now ({err}), though you can still review the shortlist.",
    "AI 暫時無法產生草稿（{err}），但你還是可以直接審閱論文清單喔。")
add("chat_sc_drafts_skipped",
    "Chưa có khóa AI nên mình tạm bỏ qua {n} bản nháp Motivation và RQ nhé.",
    "No AI key is set, so I skipped drafting Motivation and RQ for {n} papers.",
    "尚未設定 AI 金鑰，這 {n} 篇的草稿就先跳過囉。")
add("chat_sc_rank_done",
    "Xếp hạng xong {n} bài rồi nè: có {t1} bài T1 xịn sò, {t2} bài Tier 2 và {t3} bài Tier 3! 🐝",
    "Ranked all {n} papers: {t1} shiny T1 hits, {t2} Tier 2, and {t3} Tier 3! 🐝",
    "{n} 篇排序完成：{t1} 篇超讚的 T1、{t2} 篇 Tier 2、{t3} 篇 Tier 3！🐝")
add("chat_sc_review_done",
    "Mình đã duyệt xong vòng {round} và giữ lại {kept}/{shown} bài để đọc kỹ.",
    "I finished round {round} and kept {kept} of {shown} papers.",
    "我審完第 {round} 輪，從 {shown} 篇裡保留了 {kept} 篇。")
add("chat_sc_snowball_done",
    "Từ {seeds} bài bạn giữ, mình lần snowball thấy {found} bài liên quan, gồm {linked} bài nối chặt và chọn hiện {shown} bài 🐧",
    "From your {seeds} kept papers, my snowball found {found} linked papers, {linked} strongly linked, with {shown} shown 🐧",
    "從你保留的 {seeds} 篇出發，snowball 找到 {found} 篇相關文獻。其中 {linked} 篇高度關聯，已列出 {shown} 篇 🐧")

# FB-97 (Hân 05/12): topic anchor and off-topic papers
add("sc_badge_off_topic", "Lệch chủ đề", "Off-topic", "偏離主題")
add("ev_sc_topic_low", "Chỉ {on_topic}/{shown} bài có \"{anchor}\" trong tên bài hoặc abstract; các bài còn lại bị đánh dấu lệch chủ đề",
    "Only {on_topic}/{shown} papers mention \"{anchor}\" in the title or abstract; the others are marked off-topic",
    "僅 {on_topic}/{shown} 篇的標題或摘要提到「{anchor}」；其餘標為偏離主題")
add("chat_sc_topic_low",
    "Nói thật nhé: chỉ {on_topic}/{shown} bài nhắc đúng \"{anchor}\" trong tên bài hoặc abstract. Mình xếp các bài đó lên đầu, bài còn lại gắn nhãn Lệch chủ đề 🐧",
    "Honest note: only {on_topic}/{shown} papers mention \"{anchor}\" in the title or abstract. I put them first and tagged the rest Off-topic 🐧",
    "老實說：只有 {on_topic}/{shown} 篇在標題或摘要提到「{anchor}」。我把它們排在前面，其餘標為偏離主題 🐧")

# FB-98..FB-112 (Hân 05/12, Screen 1 batch 2, spec docs/specs/scout-ux-2.md)
add("sc_guide", "Hướng dẫn trò chuyện", "Chat guide", "聊天指南")
add("sc_guide_help", "Bấm một mẫu để điền vào ô ý tưởng, rồi sửa lại theo ý bạn.",
    "Click a sample to fill the idea box, then edit it your way.", "點一個範例填入想法框，再依您的需要修改。")
add("sc_close_btn", "Đóng", "Close", "關閉")
add("sc_pop_title", "Thông tin bài báo", "Paper details", "論文資訊")
add("sc_click_hint", "Bấm vào một hàng để xem tóm tắt bài và quyết định Giữ.", "Click a row to read the paper's summary and decide to Keep it.",
    "點選一列查看論文摘要並決定是否保留。")
add("sc_topic_match", "Khớp chủ đề {p}%", "Topic match {p}%", "主題相符 {p}%")
add("sc_translate", "Dịch sang tiếng Việt", "Translate", "翻譯成繁體中文")
add("sc_show_original", "Xem bản gốc tiếng Anh", "Show the English original", "顯示英文原文")
add("sc_translating", "Đang dịch…", "Translating…", "翻譯中…")
add("sc_translate_fail", "Chưa dịch được ({err}). Bản tiếng Anh vẫn ở trên.", "Could not translate ({err}). The English text is above.",
    "無法翻譯（{err}）。英文原文在上方。")
add("sc_translated_note", "Bản dịch của AI từ nháp tiếng Anh.", "AI translation of the English draft.", "AI 依英文草稿翻譯。")
add("sc_filter_title", "Lọc dữ liệu", "Filter data", "篩選資料")
add("sc_f_years", "Năm xuất bản", "Publication year", "出版年份")
add("sc_f_tier", "Hạng tạp chí tối thiểu", "Minimum journal tier", "最低期刊等級")
add("sc_f_abstract", "Có abstract", "Has an abstract", "有摘要")
add("sc_f_on_topic", "Chỉ bài đúng chủ đề", "On-topic only", "僅限符合主題")
add("sc_f_count", "Đang hiện {n} / {total} bài sau khi lọc", "Showing {n} / {total} papers after filtering", "篩選後顯示 {n} / {total} 篇")
add("sc_f_reset", "Bỏ lọc", "Clear filters", "清除篩選")
add("sc_f_empty", "Không còn bài nào khớp bộ lọc.", "No paper matches the filters.", "沒有符合篩選的論文。")
add("sc_hist_view", "Đang xem lại **{name}**. Lượt này đã xong: bấm Giữ sẽ thêm bài thẳng vào danh sách đã chọn.",
    "Reviewing **{name}** again. This search is finished: Keep adds the paper straight to your shortlist.",
    "正在重看 **{name}**。這次搜尋已完成：按「保留」會直接加入您的清單。")
add("sc_hist_added", "Đã thêm vào danh sách đã chọn: {title}", "Added to your shortlist: {title}", "已加入清單：{title}")
add("sc_hist_removed", "Đã bỏ khỏi danh sách đã chọn: {title}", "Removed from your shortlist: {title}", "已從清單移除：{title}")
add("sc_unkeep_btn", "✓ Đã giữ · bỏ khỏi danh sách", "✓ Kept · remove", "✓ 已保留 · 移除")
add("sc_matched", "Khớp với: {terms}", "Matched: {terms}", "相符詞：{terms}")
add("sc_off_topic_note", "Bài này không có từ khóa chính của bạn trong tên bài hay abstract, nên được xếp sau các bài đúng chủ đề.",
    "This paper does not mention your main topic in its title or abstract, so it is ranked after the on-topic papers.",
    "這篇論文的標題或摘要未提到您的主題，因此排在相符的論文之後。")
add("sc_hist_back", "Về ô ý tưởng", "Back to the idea box", "回到想法框")
add("pf_hist_btn", "Tra cứu lịch sử trò chuyện", "Chat history", "聊天紀錄查詢")
add("pf_hist_title", "Tra cứu lịch sử trò chuyện", "Chat history", "聊天紀錄查詢")
add("pf_hist_help", "Mỗi lượt trò chuyện được lưu kèm bảng bài đề xuất. Bấm \"Tra cứu lịch sử\" để mở lại bảng đó.",
    "Every chat is saved with its table of suggested papers. Press \"Open history\" to open that table again.",
    "每次聊天都會連同推薦論文表一起儲存。按「查詢紀錄」即可重新打開。")
add("pf_hist_range", "Khoảng ngày", "Date range", "日期範圍")
add("pf_hist_name", "Lượt tìm ngày {d} tháng {m} năm {y} lúc {hm} ({kw})", "Search of {d}/{m}/{y} at {hm} ({kw})",
    "{y}年{m}月{d}日 {hm} 的搜尋（{kw}）")
add("pf_hist_open", "Tra cứu lịch sử", "Open history", "查詢紀錄")
add("pf_hist_running", "Chờ bạn duyệt", "Waiting for your review", "等待您審閱")
add("pf_hist_done", "Đã xong", "Done", "已完成")
add("pf_hist_counts", "{shown} bài đề xuất · {kept} bài đã giữ", "{shown} suggested · {kept} kept", "推薦 {shown} 篇 · 已保留 {kept} 篇")
add("pf_hist_none", "Không có lượt tìm nào trong khoảng ngày này.", "No search in this date range.", "此日期範圍內沒有搜尋。")
add("pf_hist_missing", "Không còn bảng kết quả của lượt này.", "The results of this search are no longer stored.", "這次搜尋的結果已不在。")
