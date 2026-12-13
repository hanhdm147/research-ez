"""UI text of Research EZ (12/2026): Screens 1-3, the agent's event codes, the SJR file setting,
library links. Same keys in the 3 languages, same str.format params. Merged into V2_TEXT by ui/v2/i18n.py.
"""

from __future__ import annotations

VI, EN, ZH = "🇻🇳 Tiếng Việt", "🇬🇧 English", "🇹🇼 繁體中文"

SCOUT_TEXT = {VI: {}, EN: {}, ZH: {}}


def add(key: str, vi: str, en: str, zh: str) -> None:
    SCOUT_TEXT[VI][key], SCOUT_TEXT[EN][key], SCOUT_TEXT[ZH][key] = vi, en, zh


# ---------------------------------------------------------------- navigation
add("nav_scout", "1. Tìm & chọn bài", "1. Scout & Shortlist", "1. 搜尋與篩選")
add("nav_scout_history", "Lịch sử trò chuyện", "Chat history", "對話紀錄")
add("nav_scout_zotero", "Nhập từ Zotero", "Import from Zotero", "從 Zotero 匯入")
add("sc_nav_idea", "Trò chuyện ý tưởng", "Idea chat", "對話發想")
add("sc_nav_field", "Tìm theo lĩnh vực", "Field search", "領域探索")
add("sc_nav_locked", "Miễn phí & kết nối", "Free & connections", "免費與連線")
add("ls_nav_projects", "Dự án", "Projects", "專案列表")
add("ls_nav_unsorted", "Chưa xếp dự án", "Unsorted", "未分類")
add("ls_nav_snowball", "Mở rộng trích dẫn", "Expand citations", "引文拓展")
add("rd_nav_read", "Đọc bài", "Read paper", "閱讀論文")
add("rd_nav_matrix", "Bảng ghi chú", "Note tables", "筆記表")
add("lr_nav_table", "Bảng & nhật ký", "Table & log", "總表與紀錄")
add("nav_expand_step", "Mở mục con", "Expand section", "展開子項目")
add("nav_collapse_step", "Thu gọn mục con", "Collapse section", "收合子項目")
add("sc_nav_expand", "Mở mục con của Tìm & chọn bài", "Expand Scout & Shortlist", "展開搜尋與篩選子選單")
add("sc_nav_collapse", "Thu gọn mục con của Tìm & chọn bài", "Collapse Scout & Shortlist", "收合搜尋與篩選子選單")
add("nav_reader", "3. Đọc bài chính", "3. Key Paper Reader", "3. 關鍵論文閱讀")
add("nav_litreview", "4. Tổng quan & gap", "4. Lit Review & Gaps", "4. 文獻回顧與缺口")
add("sb_scout", "Danh sách chọn: {n} bài · có PDF {pdf} · đã đọc {read} · bài chính ⭐ {star} · thẻ gap {cards}",
    "Shortlist: {n} papers · PDF {pdf} · read {read} · key ⭐ {star} · gap cards {cards}",
    "候選清單：{n} 篇 · 有 PDF {pdf} · 已讀 {read} · 關鍵 ⭐ {star} · 缺口卡 {cards}")

# FB-90 ("Research Lab" look): short step pills in the header card and the KPI tiles
add("step_short_scout", "Tìm & chọn", "Scout", "搜尋篩選")
add("step_short_scout_library", "Thư viện", "Library", "文獻庫")
add("step_short_reader", "Đọc", "Read", "閱讀")
add("step_short_litreview", "Tổng quan & khoảng trống", "Review & gaps", "回顧與缺口")
add("kpi_shortlist", "Bài đã chọn", "Shortlisted", "候選論文")
add("kpi_pdf", "Có PDF", "Has PDF", "有 PDF")
add("kpi_read", "Đã đọc bằng AI", "Read by AI", "已由 AI 閱讀")
add("kpi_read_any", "Đã đọc", "Read", "已讀")
add("kpi_star", "Bài chính", "Key papers", "關鍵論文")
add("kpi_cards", "Thẻ gap", "Gap cards", "缺口卡")
# FB-91 ("Spark" look): the next action on the featured stat card
add("kpi_next_scout", "Tiếp: trò chuyện với đội agent", "Next: chat with the agent team", "下一步：與代理團隊對話")
add("kpi_next_pdf", "Tiếp: thêm {n} PDF", "Next: add {n} PDF(s)", "下一步：新增 {n} 份 PDF")
add("kpi_next_read", "Tiếp: đọc {n} bài", "Next: read {n} paper(s)", "下一步：閱讀 {n} 篇論文")
add("kpi_next_frame", "Tiếp: lập thẻ gap", "Next: create a gap card", "下一步：建立缺口卡")
add("kpi_next_cards", "{n} thẻ gap", "{n} gap card(s)", "{n} 張缺口卡")

# ---------------------------------------------------------------- Screen 1: Scout & Shortlist
add("sc_caption",
    "Nhập một chủ đề rộng: agent LangGraph lập truy vấn, tìm trên OpenAlex, xếp hạng theo độ liên quan và hạng tạp chí, rồi dừng để bạn chọn bài.",
    "Enter a broad topic: a LangGraph agent plans queries, searches OpenAlex, ranks by relevance and journal tier, then stops for you to pick papers.",
    "輸入一個廣泛主題：LangGraph 代理會規劃查詢、搜尋 OpenAlex、依相關性與期刊等級排序，然後停下來讓您挑選論文。")
add("sc_topic", "Chủ đề", "Topic", "主題")
add("sc_topic_ph", "vd: algorithm aversion", "e.g. algorithm aversion", "例如：algorithm aversion")
add("sc_topic_needed", "Hãy nhập chủ đề (ít nhất 3 ký tự).", "Enter a topic (at least 3 characters).",
    "請輸入主題（至少 3 個字元）。")
add("sc_years", "Năm xuất bản", "Publication years", "出版年份")
add("sc_min_tier", "Hạng tạp chí tối thiểu", "Minimum journal tier", "最低期刊等級")
add("sc_min_tier_help",
    "Tier 1 = FT50 (2026) / UTD24 / AIS-11. Tier 2 = Na Uy cấp 2, ABDC A*/A, SJR Q1 (file chính thức). Tier 3 = Na Uy cấp 1, ABDC B/C, tạp chí lõi CWTS, DOAJ hoặc Q1/Q2 ước tính. Tạp chí đạt nhiều tín hiệu thì lấy hạng cao nhất.",
    "Tier 1 = FT50 (2026) / UTD24 / AIS-11. Tier 2 = Norwegian Level 2, ABDC A*/A, SJR Q1 (official file). Tier 3 = Norwegian Level 1, ABDC B/C, CWTS core journal, DOAJ, or estimated Q1/Q2. When multiple signals apply, the highest tier wins.",
    "Tier 1 = FT50（2026）/ UTD24 / AIS-11。Tier 2 = 挪威第 2 級、ABDC A*/A、SJR Q1（官方檔案）。Tier 3 = 挪威第 1 級、ABDC B/C、CWTS 核心期刊、DOAJ 或估計 Q1/Q2。符合多項指標時取最高等級。")
add("sc_tier_1", "Tier 1", "Tier 1", "Tier 1")
add("sc_tier_2", "Tier 2", "Tier 2", "Tier 2")
add("sc_tier_3", "Tier 3", "Tier 3", "Tier 3")
add("sc_tier_0", "Mọi tạp chí", "All journals", "所有期刊")
add("sc_tier_span_1", "Tier 1", "Tier 1", "Tier 1")
add("sc_tier_span_2", "Tier 1–2", "Tier 1–2", "Tier 1–2")
add("sc_tier_span_3", "Tier 1–3", "Tier 1–3", "Tier 1–3")
add("sc_tier_span_0", "mọi tạp chí", "all journals", "所有期刊")
add("sc_own_queries", "Truy vấn của bạn (tùy chọn)", "Your own queries (optional)", "自訂查詢（可選）")
add("sc_own_queries_label", "Mỗi dòng một truy vấn; để trống thì AI lập truy vấn.",
    "One query per line; leave empty and the AI plans them.", "每行一個查詢；留空則由 AI 規劃。")
add("sc_no_openalex", "Chưa có API key OpenAlex: vào Cài đặt → API & model (miễn phí).",
    "No OpenAlex API key yet: go to Settings → API & models (free).", "尚未設定 OpenAlex API key：請前往「設定 → API 與模型」（免費）。")
add("sc_no_llm", "Chưa có khóa AI: agent vẫn chạy, nhưng truy vấn chỉ là chủ đề và không có tóm tắt Lý do nghiên cứu / câu hỏi nghiên cứu.",
    "No AI key: the agent still runs, but the query is the topic itself and there is no study rationale / research question draft.",
    "尚未設定 AI 金鑰：代理仍可執行，但查詢僅為主題本身，且不會產生動機／研究問題草稿。")
add("sc_running", "Agent đang chạy…", "The agent is running…", "代理執行中…")
add("sc_paused", "Agent đã dừng: đến lượt bạn duyệt", "The agent stopped: your review", "代理已暫停：輪到您審閱")
add("sc_finished", "Agent đã xong", "The agent finished", "代理已完成")
add("sc_failed", "Agent gặp lỗi", "The agent hit a problem", "代理發生問題")
add("sc_error", "Lỗi: {err}", "Problem: {err}", "問題：{err}")
add("sc_node_plan_queries", "① Lập truy vấn (AI)", "① Plan queries (AI)", "① 規劃查詢（AI）")
add("sc_node_search_openalex", "② Tìm trên OpenAlex", "② Search OpenAlex", "② 搜尋 OpenAlex")
add("sc_node_score_and_draft", "③ Xếp hạng & tóm tắt", "③ Rank & summarize", "③ 排序與摘要")
add("sc_node_human_review", "④ Bạn duyệt", "④ Your review", "④ 您來審閱")
add("sc_node_snowball", "Mở rộng trích dẫn", "Citation expansion", "引文拓展")
add("sc_node_persist_library", "⑥ Lưu vào Thư viện", "⑥ Save to Library", "⑥ 存入文獻庫")
add("sc_review_title_main", "Chọn bài để đọc kỹ", "Pick papers to read closely", "挑選要精讀的論文")
add("sc_review_title_snow", "Bài tìm thêm từ trích dẫn của các bài đã chọn", "Papers linked by citations to your picks",
    "與所選論文以引文相連的文獻")
add("sc_counter", "Đang hiện {shown} / {after} bài đạt {tier} (trong {unique} bài khác nhau) · {seconds} giây · ${cost}",
    "Showing {shown} / {after} papers at {tier} (of {unique} unique) · {seconds} s · ${cost}",
    "顯示 {shown} / {after} 篇符合 {tier} 的論文（共 {unique} 篇不重複）· {seconds} 秒 · ${cost}")
add("sc_from_cache", "Không kết nối được OpenAlex: đang hiện kết quả đã lưu của lần tìm trước.",
    "Cannot connect to OpenAlex: showing saved results from a previous search.",
    "無法連線至 OpenAlex：目前顯示先前搜尋儲存的結果。")
add("sc_snow_help", "Các bài được ít nhất 2 bài bạn chọn trích dẫn (hoặc trích dẫn ít nhất 2 bài đó) được ưu tiên.",
    "Papers cited by at least 2 of your picks (or citing at least 2 of them) appear first.",
    "至少被您所選 2 篇論文引用（或引用其中至少 2 篇）的文獻優先顯示。")
add("sc_nothing_shown", "Không có bài nào đạt hạng tối thiểu. Hãy hạ hạng tối thiểu hoặc đổi chủ đề.",
    "No papers meet the minimum tier. Lower the minimum tier or change your topic.",
    "沒有論文達到最低期刊等級。請調降最低等級或更換主題。")
add("sc_keep", "Giữ bài này", "Keep this paper", "保留此論文")
add("sc_cites", "{n} trích dẫn", "{n} citations", "{n} 次引用")
add("sc_score", "điểm {s}", "score {s}", "分數 {s}")
add("sc_in_shortlist", "đã có trong danh sách", "already in shortlist", "已在候選清單中")
add("sc_signals", "Tín hiệu hạng: {signals}", "Tier signals: {signals}", "等級指標：{signals}")
add("sc_unranked", "Chưa xếp hạng (không có trong danh sách đã nạp)", "Unranked (not in loaded lists)",
    "未分級（不在已載入名單中）")
add("sc_unranked_help",
    "Có thể là tạp chí mới, tên chưa khớp hoặc không nằm trong danh sách nào đã nạp. Không có nghĩa là chất lượng thấp.",
    "This may be a new journal, an unmatched name, or one outside the loaded lists. It does not mean low quality.",
    "可能是新創期刊、名稱未比對成功，或不在已載入名單中，不代表品質較低。")
add("sc_rank_t1", "Hạng đỉnh do Research EZ tổng hợp từ nhiều bảng xếp hạng, mang tính chất tham khảo.",
    "Top tier compiled by Research EZ from multiple rankings for reference.", "Research EZ 綜合多項排名整理的頂尖等級，僅供參考。")
add("sc_rank_t2", "Hạng cao do Research EZ tổng hợp từ nhiều bảng xếp hạng, mang tính chất tham khảo.",
    "High tier compiled by Research EZ from multiple rankings for reference.", "Research EZ 綜合多項排名整理的高等級，僅供參考。")
add("sc_rank_t3", "Hạng chuẩn do Research EZ tổng hợp từ nhiều bảng xếp hạng, mang tính chất tham khảo.",
    "Standard tier compiled by Research EZ from multiple rankings for reference.", "Research EZ 綜合多項排名整理的標準等級，僅供參考。")
add("sc_rank_sjr", "Nhóm tứ phân vị chính thức của tạp chí theo SCImago Journal Rank.",
    "Official journal quartile in SCImago Journal Rank.", "SCImago Journal Rank 官方期刊四分位。")
add("sc_rank_est", "Tứ phân vị ước tính từ số trích dẫn trung bình hai năm trên OpenAlex, so với tạp chí lõi cùng phân ngành.",
    "Estimated quartile based on two-year average citations in OpenAlex, compared with core journals in the same subfield.",
    "依據 OpenAlex 兩年平均引用次數，與同子領域核心期刊比較推估的四分位。")
add("sc_rank_abdc", "Hạng của tạp chí trong danh sách kinh doanh của Australian Business Deans Council.",
    "Journal rating on the Australian Business Deans Council list.", "澳洲商學院院長委員會（ABDC）商管期刊名單評級。")
add("sc_rank_ajg", "Hạng của tạp chí trong Academic Journal Guide của Chartered ABS.",
    "Journal rating in the Chartered ABS Academic Journal Guide.", "英國特許商學院協會（Chartered ABS）《學術期刊指南》評級。")
add("sc_rank_ft50", "Nằm trong danh sách 50 tạp chí Financial Times dùng để xếp hạng nghiên cứu của trường kinh doanh.",
    "Included in the 50 journals used by Financial Times to rank business school research.", "收錄於《金融時報》評估商學院研究表現的 50 本期刊名單。")
add("sc_rank_utd24", "Nằm trong danh sách 24 tạp chí UT Dallas dùng để xếp hạng nghiên cứu kinh doanh.",
    "Included in the 24 journals used by UT Dallas to rank business research.", "收錄於德州大學達拉斯分校評估商管研究的 24 本期刊名單。")
add("sc_rank_ais-11", "Nằm trong danh sách tạp chí hàng đầu ngành hệ thống thông tin của AIS.",
    "Included in the AIS basket of leading information systems journals.", "收錄於 AIS 資訊系統領域頂尖期刊名單。")
add("sc_rank_core", "Được CWTS xác định là tạp chí lõi trên OpenAlex.",
    "Identified by CWTS as a core journal on OpenAlex.", "經 CWTS 在 OpenAlex 中認定為核心期刊。")
add("sc_rank_no-1", "Cấp 1 trong danh mục kênh xuất bản học thuật của Na Uy.",
    "Level 1 in the Norwegian Register for Scientific Journals, Series and Publishers.", "挪威學術出版名錄第 1 級。")
add("sc_rank_no-2", "Cấp 2, cấp cao trong danh mục kênh xuất bản học thuật của Na Uy.",
    "Level 2 (higher tier) in the Norwegian Register for Scientific Journals, Series and Publishers.", "挪威學術出版名錄第 2 級（較高等級）。")
add("sc_rank_doaj", "Có tên trong danh mục tạp chí truy cập mở DOAJ.",
    "Indexed in the Directory of Open Access Journals (DOAJ).", "收錄於開放取用期刊名錄（DOAJ）。")
add("sc_badge_review", "Tổng quan", "Review", "文獻回顧")
add("sc_badge_seminal", "Kinh điển (>300 trích dẫn)", "Seminal (>300 citations)", "經典（>300 次引用）")
add("sc_badge_recent", "Mới", "Recent", "最新")
add("sc_badge_no_abstract", "Thiếu tóm tắt", "No abstract", "缺少摘要")
add("sc_cited_by_picks", "Được {n} bài bạn chọn trích dẫn", "Cited by {n} of your picks", "被您所選的 {n} 篇引用")
add("sc_cites_picks", "Trích dẫn {n} bài bạn chọn", "Cites {n} of your picks", "引用您所選的 {n} 篇")
add("sc_motivation", "Lý do nghiên cứu", "Study rationale", "研究動機")
add("sc_rq", "Research question", "Research question", "研究問題（Research question）")   # FB-107
add("sc_draft_note", "Lý do nghiên cứu được tóm tắt bằng AI", "Study rationale summarized by AI", "由 AI 摘要的研究動機")
add("sc_abstract", "Tóm tắt", "Abstract", "摘要")
add("sc_no_abstract_text", "Chưa tìm thấy tóm tắt công khai cho bài này (đã thử OpenAlex, Crossref và Semantic Scholar).",
    "No public abstract found for this paper (checked OpenAlex, Crossref, and Semantic Scholar).", "找不到此論文的公開摘要（已查詢 OpenAlex、Crossref 與 Semantic Scholar）。")
add("sc_curiosity", "Điều gì ở câu hỏi nghiên cứu này làm bạn tò mò? (tùy chọn)", "What makes you curious about this research question? (optional)",
    "這個研究問題哪裡讓您好奇？（可選）")
add("sc_curiosity_ph", "5–10 chữ", "5–10 words", "5–10 個字")
add("sc_snow_toggle", "Mở rộng từ trích dẫn của các bài đã chọn",
    "Expand from citations of selected papers", "從所選論文的引文拓展")
add("sc_snow_toggle_help", "Một vòng duyệt nữa, chỉ với các bài liên kết nhiều nhất và đạt hạng tối thiểu.",
    "One more review round, only with the most linked papers that meet the minimum tier.",
    "再一輪審閱，只包含連結最多且達到最低等級的論文。")
add("sc_save_picks", "Lưu {n} bài đã chọn", "Save {n} picks", "儲存 {n} 篇所選論文")
add("sc_done", "Đã lưu {kept} bài. Danh sách hiện có {total} bài.", "Saved {kept} papers. The shortlist now holds {total}.",
    "已儲存 {kept} 篇。候選清單目前共 {total} 篇。")
add("sc_go_library_after_save", "Sắp xếp và thêm PDF trong Thư viện",
    "Organize & add PDFs in Library", "前往文獻庫整理並新增 PDF")
add("sc_table_pick_hint", "Bấm vào tên bài để đọc và chọn Giữ, rồi bấm Lưu.",
    "Click a paper title to read it and choose Keep, then Save", "點選篇名閱讀並選擇「保留」，再按「儲存」。")
add("sc_new_search", "Bắt đầu cuộc trò chuyện mới", "Start new conversation", "開始新對話")
add("sc_topic_now", "Chủ đề: {topic}", "Topic: {topic}", "主題：{topic}")
add("sc_pending", "Có {n} lượt tìm đang chờ bạn duyệt.", "{n} search(es) wait for your review.", "有 {n} 次搜尋等待您審閱。")
add("sc_pending_pick", "Lượt tìm", "Search", "搜尋")
add("sc_pending_open", "Tiếp tục duyệt", "Resume review", "繼續審閱")
add("sc_shortlist_now", "**Danh sách đã chọn: {n} bài** (Tier 1: {t1} · bài chính ⭐ {star})",
    "**Shortlist: {n} papers** (Tier 1: {t1} · key ⭐ {star})", "**候選清單：{n} 篇**（Tier 1：{t1} · 關鍵 ⭐ {star}）")

# agent / search event codes (live step log)
add("ev_sc_queries_llm", "AI lập {n} truy vấn", "AI planned {n} queries", "AI 規劃了 {n} 個查詢")
add("ev_sc_queries_user", "Dùng {n} truy vấn của bạn", "Using your {n} queries", "使用您的 {n} 個查詢")
add("ev_sc_queries_fallback", "Không dùng AI: tìm theo chính chủ đề ({n} truy vấn)",
    "No AI: searching the topic itself ({n} queries)", "未使用 AI：直接以主題搜尋（{n} 個查詢）")
add("ev_sc_search_done",
    "{returned} kết quả → {unique} bài khác nhau → {after_tier} đạt hạng → hiện {shown} · {seconds} giây · ${cost}",
    "{returned} hits → {unique} unique papers → {after_tier} at tier → {shown} shown · {seconds} s · ${cost}",
    "{returned} 筆結果 → {unique} 篇不重複 → {after_tier} 篇達等級 → 顯示 {shown} 篇 · {seconds} 秒 · ${cost}")
add("ev_sc_abstracts_filled", "Crossref bổ sung {found} tóm tắt", "Crossref filled {found} paper summaries",
    "Crossref 補上 {found} 篇摘要")
add("ev_sc_drafts_done", "AI nháp Lý do nghiên cứu cho {n} / {of} bài (1 lần gọi)",
    "AI drafted study rationale for {n} / {of} papers (1 call)", "AI 為 {n} / {of} 篇論文草擬研究原因（1 次呼叫）")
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
add("ev_sc_abstracts", "Crossref: {found} / {tried} tóm tắt", "Crossref: {found} / {tried} paper summaries",
    "Crossref：{found} / {tried} 篇摘要")
add("ev_sc_from_cache", "Dùng kết quả đã lưu ngày {saved}", "Using the result saved on {saved}", "使用 {saved} 儲存的結果")
add("ev_sc_snowball", "mở rộng từ trích dẫn: {seeds} bài gốc, {linked} liên kết, {fetched} đã tải",
    "citation expansion: {seeds} seeds, {linked} linked, {fetched} fetched", "引文拓展：{seeds} 篇起點、{linked} 篇相關、已取得 {fetched} 篇")

# ---------------------------------------------------------------- Screen 2: Key Paper Reader
add("rd_caption",
    "Chỉ cần PDF của các bài đã chọn. AI đọc các trang quan trọng (một lần gọi mỗi bài); mỗi ý có số trang và được kiểm tra với PDF.",
    "PDFs only for your picks. The AI reads the key pages (one call per paper); every item has a page and is checked against the PDF.",
    "只需所選論文的 PDF。AI 閱讀重點頁面（每篇一次呼叫）；每個項目都有頁碼並與 PDF 核對。")
add("help_page_reader",
    "**3. Đọc bài chính**\n\n- Chỉ hiển thị các bài trong dự án có PDF trên máy.\n- ✅ **Đọc bài**: Đọc PDF trên máy và đồng bộ trạng thái đọc với Thư viện. ⚠ **Đọc thủ công**: Tính năng này không dùng AI.\n- **Bảng ghi chú**: Tạo bảng ma trận tối đa 20 cột, bôi đen đoạn văn để gán cột kèm số trang (p.X) và xuất CSV / Excel.\n- ⭐ Đánh dấu bài chính để đưa bài lên đầu danh sách.",
    "**3. Key Paper Reader**\n\n- Shows project papers with a local PDF.\n- ✅ **Read paper**: Read the PDF on your computer and sync your reading status with the Library. ⚠ **Manual reading**: This feature uses no AI.\n- **Note table**: Create matrix tables with up to 20 columns, highlight text to assign it with a page number (p.X), and export to CSV / Excel.\n- ⭐ Mark a key paper to move it to the top of the list.",
    "**3. 精讀關鍵論文**\n\n- 僅顯示專案中已有本機 PDF 的論文。\n- ✅ **閱讀論文**：在本機閱讀 PDF，並與文獻庫同步閱讀狀態。⚠ **手動閱讀**：此功能不使用 AI。\n- **筆記表**：建立最多 20 欄的矩陣，反白段落即可填入欄位並保留頁碼 (p.X)，支援匯出 CSV / Excel。\n- ⭐ 標記關鍵論文，將它移到清單最上方。")
add("rd_empty", "Chưa có bài nào trong danh sách. Hãy trò chuyện với đội agent ở Tìm & chọn bài.", "The shortlist is empty. Chat with the agent team in Scout & Shortlist.",
    "候選清單是空的。請在「搜尋與篩選」與代理團隊聊聊。")
add("rd_go_scout", "← Mở Tìm & chọn bài", "← Open Scout & Shortlist", "← 開啟搜尋與篩選")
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
add("rd_fetch_oa", "⬇️ Tải bản truy cập mở", "⬇️ Download open-access PDF", "⬇️ 下載開放取用 PDF")
add("rd_fetch_failed", "Không tải được bản truy cập mở ({error}). Hãy mở qua thư viện hoặc tự tải lên.",
    "The open-access copy could not be fetched ({error}). Open it via your library or upload it.",
    "無法取得開放取用版本（{error}）。請透過圖書館開啟或自行上傳。")
add("rd_links", "Liên kết", "Links", "連結")
add("rd_link_doi", "DOI", "DOI", "DOI")
add("rd_link_scholar", "Google Scholar", "Google Scholar", "Google Scholar")
add("rd_link_library", "Mở qua thư viện", "Open via library", "透過圖書館開啟")
add("rd_apa", "Trích dẫn APA 7 (bấm biểu tượng để sao chép)", "APA 7 citation (click icon to copy)",
    "APA 7 引用格式（點擊圖示複製）")
add("rd_read", "Đọc bằng AI", "Read with AI", "用 AI 閱讀")
add("rd_reread", "Đọc lại", "Read again", "重新閱讀")
add("rd_reading", "AI đang đọc các trang đã chọn… (model miễn phí: thường 1–2 phút)", "The AI is reading the selected pages… (free models: usually 1–2 minutes)", "AI 正在閱讀所選頁面…（免費模型：通常 1–2 分鐘）")
add("rd_no_llm", "Chưa có khóa AI: vào Cài đặt → Khóa API.", "No AI key: open Settings → API keys.",
    "尚未設定 AI 金鑰：請到「設定 → API 金鑰」。")
add("rd_failed", "AI chưa trả lời được: {err}", "The AI could not answer: {err}", "AI 無法回答：{err}")
add("rd_pages_sent", "Trang PDF đã gửi: {pages}", "PDF pages sent: {pages}", "已送出的 PDF 頁：{pages}")
add("rd_not_read", "Chưa đọc. Bấm \"Đọc bằng AI\".", "Not read yet. Click \"Read with AI\".", "尚未閱讀。請按「用 AI 閱讀」。")
add("rd_f_motivation", "Lý do nghiên cứu", "Study rationale", "研究動機")
add("rd_f_rq", "Câu hỏi nghiên cứu", "Research question", "研究問題")
add("rd_f_method", "Phương pháp", "Method", "研究方法")
add("rd_f_hypothesis", "Giả thuyết & kết quả", "Hypotheses & results", "假設與結果")
add("rd_f_limitation", "Hạn chế (tác giả nêu)", "Limitations (author-stated)", "研究限制（作者所述）")
add("rd_f_future", "Hướng nghiên cứu tương lai (tác giả nêu)", "Future research (author-stated)", "未來研究方向（作者所述）")
add("rd_verified", "§ Đã kiểm p.{page}", "§ Verified p.{page}", "§ 已核對 p.{page}")
add("rd_paraphrased", "⚠ Diễn giải, cần xem", "⚠ Paraphrased – check", "⚠ 轉述內容，請核對")
add("rd_edited", "✏️ Bạn đã sửa", "✏️ Edited by you", "✏️ 您已修改")
add("rd_open_pdf", "Mở trang PDF, câu trích được tô vàng", "Open the PDF page with the quote boxed", "開啟 PDF 頁面並標示引文")
add("rd_edit", "Sửa", "Edit", "編輯")
add("rd_result", "Kết quả", "Result", "結果")
add("rd_save", "Lưu", "Save", "儲存")
add("rd_res_supported", "Được ủng hộ", "Supported", "獲支持")
add("rd_res_not_supported", "Không được ủng hộ", "Not supported", "未獲支持")
add("rd_res_partial", "Ủng hộ một phần", "Partially supported", "部分支持")
add("rd_res_unclear", "Chưa rõ", "Unclear", "不明確")

# ---------------------------------------------------------------- Screen 3: Lit Review & Gap Leads
add("lr_caption",
    "Bảng tổng quan, các khoảng trống do chính tác giả nêu (nguyên văn, có trang) và thẻ khoảng trống.",
    "The review table, the gaps the authors state themselves (verbatim, with pages) and gap cards.",
    "文獻總表、作者自己指出的缺口（原文、附頁碼），以及缺口卡。")
add("help_page_litreview",
    "**4. Tổng quan & khoảng trống**\n\n- **Nhật ký tìm & lọc**: số bài ở mỗi bước (kiểu PRISMA).\n- **Bảng tổng quan**: trích dẫn, tạp chí, Lý do nghiên cứu, câu hỏi nghiên cứu, giả thuyết & kết quả, phương pháp, hạn chế.\n- **Khoảng trống do tác giả nêu**: tick 2–3 câu, bấm **Tạo thẻ khoảng trống**.\n- Thẻ có 4 ô: *Điều đã biết* (AI có thể nháp 2 câu chỉ từ các câu đã chọn), *Khoảng trống* (chính các câu trích), *câu hỏi nghiên cứu & phạm vi* và *Đóng góp* (bạn tự viết; AI không viết).\n- Xuất Excel, BibTeX, ghi chú Markdown và lịch họp hoặc gửi sang Zotero.",
    "**4. Lit Review & Gaps**\n\n- **Search & screening log**: paper counts per step (PRISMA-style).\n- **Review table**: citation, journal, study rationale, research question, hypotheses & results, method, limitations.\n- **Author-stated gaps**: tick 2–3 quotes and click **Create gap card**.\n- Each card has 4 fields: *What is known* (AI may draft 2 sentences strictly from selected quotes), *Observed gap* (the quotes themselves), *Research question & scope*, and *Contribution* (written by you; never by AI).\n- Export Excel, BibTeX, Markdown notes, meeting calendar, or send to Zotero.",
    "**4. 文獻回顧與缺口**\n\n- **搜尋與篩選紀錄**：各步驟論文數量（PRISMA 風格）。\n- **文獻總表**：引用、期刊、研究動機、研究問題、假設與結果、方法、限制。\n- **作者指出的缺口**：勾選 2–3 則引文後點擊**建立缺口卡**。\n- 每張缺口卡含 4 欄：*已知內容*（AI 僅可依所選引文草擬 2 句）、*研究缺口*（原句引文）、*研究問題與範圍*及*研究貢獻*（由您自行撰寫，AI 不代寫）。\n- 支援匯出 Excel、BibTeX、Markdown 筆記、會議行事曆或傳送至 Zotero。")
add("lr_log_n_returned", "Kết quả OpenAlex", "OpenAlex hits", "OpenAlex 結果")
add("lr_log_n_unique", "Bài khác nhau", "Unique papers", "不重複論文")
add("lr_log_n_after_tier", "Đạt hạng", "At minimum tier", "達最低等級")
add("lr_log_n_shown", "Đã xem", "Screened", "已篩選")
add("lr_log_n_kept", "Giữ lại", "Kept", "保留")
add("lr_log_n_snow_found", "Tìm thêm từ trích dẫn", "Found via citations", "從引文找到")
add("lr_log_n_snow_shown", "Đã lọc bài từ trích dẫn", "Screened from citations", "已篩選引文文獻")
add("lr_log_n_snow_kept", "Đã giữ bài từ trích dẫn", "Kept from citations", "已保留引文文獻")
add("lr_log_n_with_pdf", "Có PDF", "With PDF", "有 PDF")
add("lr_log_n_read", "Đã đọc bằng AI", "Read by AI", "已由 AI 閱讀")   # same count and words as kpi_read (05/12)
add("lr_log_n_key", "Bài chính", "Key papers", "關鍵論文")
add("lr_log_runs", "{n} lượt tìm", "{n} search runs", "{n} 次搜尋")
add("lr_run_line", "{date} · {topic} · {queries} · {years} · {tier} · {returned} kết quả → giữ {kept}",
    "{date} · {topic} · {queries} · {years} · {tier} · {returned} hits → {kept} kept",
    "{date} · {topic} · {queries} · {years} · {tier} · {returned} 筆結果 → 保留 {kept}")
add("lr_table_title", "Bảng tổng quan", "Review table", "文獻總表")
add("lr_abstract_only", "{n} bài chưa đọc PDF: Lý do nghiên cứu / câu hỏi nghiên cứu là nháp từ tóm tắt.",
    "{n} papers not read yet: the study rationale and research question are drafts based on the paper summary.", "{n} 篇尚未閱讀 PDF：其動機／研究問題為摘要草稿。")
add("lr_col_citation", "Trích dẫn", "Citation", "引用")
add("lr_col_journal", "Tạp chí", "Journal", "期刊")
add("lr_col_motivation", "Lý do nghiên cứu", "Why the study was done", "研究原因")
add("lr_col_rq", "Câu hỏi nghiên cứu", "Research question", "研究問題")
add("lr_col_hypotheses", "Giả thuyết & kết quả", "Key hypotheses & results", "主要假設與結果")
add("lr_col_method", "Phương pháp", "Method", "研究方法")
add("lr_col_limitations", "Hạn chế", "Limitations", "限制")
add("lr_col_future", "Hướng tương lai", "Future research", "未來研究")
add("lr_col_curiosity", "Vì sao tôi chọn", "Why I picked it", "選用理由")
add("lr_col_doi", "DOI", "DOI", "DOI")
add("lr_col_key", "Bài chính", "Key paper", "關鍵論文")
add("lr_col_known", "Điều đã biết", "What is known", "已知內容")
add("lr_col_observed", "Khoảng trống quan sát được", "Observed gap", "觀察到的缺口")
add("lr_col_rq_scope", "Câu hỏi nghiên cứu & phạm vi", "Research question & scope", "研究問題與範圍")
add("lr_col_contribution", "Đóng góp", "Contribution", "貢獻")
add("lr_col_card", "Thẻ khoảng trống", "Gap card", "缺口卡")
add("lr_col_quote", "Câu trích", "Quote", "引文")
add("lr_col_page", "Trang PDF", "PDF page", "PDF 頁")
add("lr_col_paper", "Bài", "Paper", "論文")
add("lr_col_kind", "Loại", "Kind", "類型")
add("lr_col_verify", "Kiểm tra câu trích", "Quote check", "引文核對")
add("lr_col_count", "Số lượng", "Count", "數量")
add("lr_col_step", "Bước", "Step", "步驟")
add("lr_leads_title", "Gợi ý khoảng trống từ bài báo", "Gap leads from papers", "文獻中的研究缺口線索")
add("lr_leads_help", "Hạn chế và hướng nghiên cứu từ bảng ghi chú và dữ liệu đọc đã lưu. Chọn 2–3 câu để tạo thẻ.",
    "Limitations and future research from note tables and saved reading data. Pick 2–3 quotes to build a card.",
    "來自筆記表與已儲存閱讀資料的限制與未來研究。勾選 2–3 句以建立卡片。")
add("lr_pick", "Chọn câu này", "Pick this quote", "選擇此引文")
add("lr_picked", "Đã chọn {n} câu (tốt nhất 2–3, từ nhiều bài khác nhau).",
    "{n} quotes picked (best: 2–3, from different papers).", "已選 {n} 句（最好 2–3 句，來自不同論文）。")
add("lr_cards_title", "Thẻ khoảng trống", "Gap cards", "缺口卡")
add("lr_cards_help", "Một trang nháp ý tưởng có bằng chứng. AI không viết câu hỏi nghiên cứu và Đóng góp.",
    "A one-page, evidence-backed idea draft. The AI does not write the research question or the Contribution.",
    "一頁有證據支持的構想草稿。AI 不撰寫研究問題與貢獻。")
add("lr_new_card", "Tạo thẻ khoảng trống", "Create gap card", "建立缺口卡")
add("lr_card_title", "Tên thẻ", "Card title", "卡片名稱")
add("lr_card_title_ph", "vd: Né tránh thuật toán trong dịch vụ du lịch", "e.g. Algorithm aversion in tourism services",
    "例如：旅遊服務中的演算法厭惡")
add("lr_weak_gap", "⚠ Gap còn yếu: mọi câu trích đều từ cùng một bài. Một gap mạnh hơn khi nhiều bài cùng nhắc tới.",
    "⚠ Weak gap: every quote comes from the same paper. A gap is stronger when several papers point to it.",
    "⚠ 缺口較弱：所有引文都來自同一篇論文。多篇論文共同指出的缺口更有力。")
add("lr_draft_known", "Nháp \"Điều đã biết\" từ các câu này", "Draft \"What is known\" from these quotes",
    "根據這些引文草擬「已知內容」")
add("lr_draft_known_help", "Một lần gọi AI, tối đa 2 câu, chỉ dùng các câu trích đã chọn.",
    "One AI call, at most 2 sentences, using only the selected quotes.", "一次 AI 呼叫，最多 2 句，只使用所選引文。")
add("lr_known_draft", "Nháp AI: {text}", "AI draft: {text}", "AI 草稿：{text}")
add("lr_use_draft", "Dùng nháp này", "Use this draft", "使用此草稿")
add("lr_rq_ph", "Câu hỏi bạn thật sự muốn trả lời, và phạm vi (bối cảnh, đối tượng, phương pháp)",
    "The question you really want to answer, and its scope (context, population, method)",
    "您真正想回答的問題及其範圍（情境、對象、方法）")
add("lr_contribution_ph", "Trả lời được câu hỏi nghiên cứu này thì đóng góp gì mới?", "If you answer this research question, what is new?",
    "如果回答了這個研究問題，新的貢獻是什麼？")
add("lr_user_only", "Ô 3 và 4 do bạn tự viết.", "Boxes 3 and 4 are yours to write.", "第 3、4 欄由您撰寫。")
add("lr_save_card", "Lưu thẻ", "Save card", "儲存卡片")
add("lr_delete_card", "Xóa thẻ", "Delete card", "刪除卡片")
add("lr_saved", "Đã lưu", "Saved", "已儲存")
add("lr_export_title", "Xuất file", "Export", "匯出")
add("lr_dl_xlsx", "Xuất Excel (.xlsx)", "Export Excel (.xlsx)", "匯出 Excel (.xlsx)")
add("lr_dl_bib", ".bib", ".bib", ".bib")

# ---------------------------------------------------------------- Settings: SJR file, library proxy
add("sjr_title", "File SJR (tùy chọn)", "SJR file (optional)", "SJR 檔案（可選）")
add("sjr_body",
    "Không có file: app dùng **Q1 / Q2 ước tính** từ OpenAlex. Có file: tạp chí được gắn **SJR Q1 (chính thức)**.\n\n1. Mở [trang xếp hạng SCImago]({page}) (hoặc [tải ngay file mới nhất]({download})).\n2. Bấm **Download data** ở góc phải danh sách; trình duyệt lưu file `scimagojr <năm>.csv`.\n3. Kéo file đó vào ô bên dưới.\n\nFile chỉ nằm trên máy này (`data/sjr/`, không đưa lên GitHub): SCImago cần cho phép bằng văn bản trước khi phân phối dữ liệu của họ.",
    "Without a file: the app uses **estimated Q1 / Q2** from OpenAlex. With a file: journals receive **SJR Q1 (official)**.\n\n1. Open the [SCImago journal ranking page]({page}) (or [download the latest file now]({download})).\n2. Click **Download data** at the top right of the list; your browser saves `scimagojr <year>.csv`.\n3. Drag that file into the box below.\n\nThe file stays locally on this computer (`data/sjr/`, never pushed to GitHub): SCImago requires written permission before redistributing its data.",
    "未載入檔案時：程式使用 OpenAlex 的**估計 Q1 / Q2**。載入檔案後：期刊將標示為 **SJR Q1（官方）**。\n\n1. 開啟 [SCImago 期刊排名頁面]({page})（或[立即下載最新檔案]({download})）。\n2. 點擊清單右上方的 **Download data**，瀏覽器會儲存 `scimagojr <年份>.csv`。\n3. 將該檔案拖曳至下方區塊。\n\n檔案僅保存於本機（`data/sjr/`，不會上傳至 GitHub）：SCImago 規定散布其資料須事先取得書面授權。")
add("sjr_upload", "File SCImago (.csv)", "SCImago file (.csv)", "SCImago 檔案（.csv）")
add("sjr_loaded", "✅ Đã nạp: **SJR {year}** · {n} tạp chí · `{name}`", "✅ Loaded: **SJR {year}** · {n} journals · `{name}`",
    "✅ 已載入：**SJR {year}** · {n} 本期刊 · `{name}`")
add("sjr_year_unknown", "không rõ năm", "unknown year", "年份不明")
add("sjr_outdated", "Dữ liệu SJR {year} có thể đã cũ: hãy tải file mới ở trang SCImago.",
    "SJR {year} data may be outdated: please download a newer file from SCImago.", "SJR {year} 資料可能已過時，請至 SCImago 下載最新版本。")
add("sjr_none", "Chưa có file: đang dùng Q1 / Q2 ước tính từ OpenAlex.", "No file loaded: using estimated Q1 / Q2 from OpenAlex.",
    "尚未載入檔案：目前使用 OpenAlex 的估計 Q1 / Q2。")
add("sjr_bad", "File này không giống file SCImago (cần cột Issn và SJR Best Quartile).",
    "This does not look like a SCImago file (requires Issn and SJR Best Quartile columns).",
    "此檔案格式不符合 SCImago 規定（需包含 Issn 與 SJR Best Quartile 欄位）。")
add("sjr_save", "Nạp file", "Load file", "載入檔案")
add("sjr_remove", "Gỡ file", "Remove file", "移除檔案")
add("px_title", "Truy cập qua thư viện (tùy chọn)", "Library access (optional)", "圖書館存取（可選）")
add("px_body",
    "Dán tiền tố proxy của thư viện trường (EZproxy), vd. `https://ezproxy.truong.edu.vn/login?url=`. Nút **Mở qua thư viện** ở Đọc bài chính sẽ mở DOI qua proxy với tài khoản trường của bạn.",
    "Paste your university library proxy prefix (EZproxy), e.g., `https://ezproxy.university.edu/login?url=`. The **Open via library** button in Key Paper Reader will open DOIs through your campus login.",
    "貼上學校圖書館的代理伺服器前綴（EZproxy），例如 `https://ezproxy.university.edu.tw/login?url=`。在精讀關鍵論文點擊**透過圖書館開啟**時，即會透過校園帳號開啟 DOI。")
add("px_label", "Tiền tố proxy", "Proxy prefix", "代理前綴")
add("px_save", "Lưu", "Save", "儲存")
add("px_saved", "Đã lưu tiền tố proxy.", "Proxy prefix saved.", "已儲存代理前綴。")
add("px_bad", "Tiền tố phải bắt đầu bằng https:// hoặc http://", "Prefix must start with https:// or http://",
    "前綴必須以 https:// 或 http:// 開頭")

# ---------------------------------------------------------------- Screen 2: viewer (split layout)
add("rd_prev", "Trang trước", "Previous page", "上一頁")
add("rd_next", "Trang sau", "Next page", "下一頁")
add("rd_zoom_out", "Thu nhỏ", "Zoom out", "縮小")
add("rd_zoom_in", "Phóng to", "Zoom in", "放大")
add("rd_fit_width", "Vừa chiều rộng", "Fit width", "符合寬度")
add("rd_pdf_panel", "Bảng điều hướng PDF", "PDF navigation panel", "PDF 導覽面板")
add("rd_outline", "Mục lục", "Outline", "大綱")
add("rd_no_outline", "PDF này không có mục lục.", "This PDF has no table of contents.", "這份 PDF 沒有目錄大綱。")
add("rd_thumbnails", "Ảnh thu nhỏ", "Thumbnails", "頁面縮圖")
add("rd_page_of", "Trang (trên {n})", "Page (of {n})", "頁碼（共 {n} 頁）")
add("rd_zoom", "Thu phóng", "Zoom", "縮放")
add("rd_search", "Tìm trong PDF", "Search in PDF", "搜尋 PDF 內容")
add("rd_search_ph", "Tìm trong PDF, vd: sample size", "Search in PDF, e.g., sample size", "搜尋 PDF，例如：sample size")
add("rd_search_none", "Không thấy trong PDF.", "Not found in this PDF.", "在此 PDF 中找不到相符內容。")
add("rd_marks_missing", "{n} câu trích của trang này chưa được tô (không tìm thấy nguyên văn).",
    "{n} quotes of this page could not be boxed (exact words not found).", "本頁有 {n} 句引文無法標示（找不到原文）。")
add("rd_evidence_cards", "Thẻ dẫn chứng", "Evidence cards", "證據卡片")
add("rd_note", "Ghi chú bên lề", "Margin notes", "側邊筆記")
add("rd_note_ph", "Ý của bạn khi đọc bài này", "Your thoughts while reading this paper", "寫下您閱讀這篇論文時的想法")
add("rd_status_label", "Trạng thái đọc", "Reading status", "閱讀狀態")
add("rd_st_unread", "Chưa đọc", "Unread", "未讀")
add("rd_st_skimmed", "Đang đọc", "Reading", "閱讀中")
add("rd_st_read", "Đã đọc", "Read", "已讀")

# ---------------------------------------------------------------- UX walk 2026-12-04
add("sc_next_running", "⏳ Đang chạy: {step}…", "⏳ Running: {step}…", "⏳ 執行中：{step}…")
add("sc_wait_draft", "Các model AI miễn phí có thể mất 1–2 phút cho bước này.",
    "Free AI models can take 1–2 minutes for this step.",
    "免費 AI 模型在此步驟可能需要 1–2 分鐘。")
add("sc_queries_used", "Truy vấn đã dùng ({n})", "Queries used ({n})", "使用的查詢（{n}）")
add("next_step_empty_scout", "Chưa có bài nào trong danh sách chọn: trò chuyện với đội agent ở Tìm & chọn bài và giữ vài bài trước đã.",
    "Your shortlist is empty: chat with the agent team in Scout & Shortlist and keep some papers first.",
    "候選清單是空的：請先在「搜尋與篩選」與代理團隊聊聊並保留幾篇論文。")
add("next_step_empty_reader", "Chưa đọc bài nào: mở một bài có PDF rồi điền các ô cột phía trên trang trước đã.",
    "No paper read yet: open one with a PDF and fill the column boxes above the page first.",
    "尚未閱讀任何論文：請先開啟一篇有 PDF 的論文，並填寫頁面上方的欄位。")
add("rd_proxy_hint", "Mẹo: dán link proxy thư viện trường (EZproxy) trong Cài đặt để có nút \"Mở qua thư viện\" cho bài không có bản mở.",
    "Tip: paste your university library proxy link (EZproxy) in Settings to enable \"Open via library\" for paywalled papers.",
    "小技巧：在「設定」貼上學校圖書館代理（EZproxy）連結，即可針對非開放論文使用「透過圖書館開啟」。")
add("ev_llm_try", "Gửi cho {provider} · {model} (lần thử {attempt})", "Sending to {provider} · {model} (attempt {attempt})",
    "傳送至 {provider} · {model}（第 {attempt} 次）")
add("ev_llm_switch", "{provider} không dùng được, chuyển sang nhà cung cấp kế ({err})",
    "{provider} is not available, trying the next provider ({err})", "{provider} 無法使用，改用下一個提供者（{err}）")

# ---------------------------------------------------------------- UX review 04/12 (FB-75..79)
add("rd_cite_links", "Trích dẫn", "Citations", "引用資訊")
# background jobs (issue 1)
add("bg_kind_scout", "Tìm bài", "Scout search", "搜尋論文")
add("bg_kind_draft", "Nháp tóm tắt", "Drafting summaries", "草擬摘要")
add("bg_kind_read", "Đọc bài bằng AI", "AI reading", "AI 閱讀")
add("bg_progress", "{kind}: {done}/{total} · {time}", "{kind}: {done}/{total} · {time}", "{kind}：{done}/{total} · {time}")
add("bg_cancel", "Hủy", "Cancel", "取消")
add("bg_cancel_help", "Dừng sau bước đang chạy (một lần gọi AI đang chạy không cắt ngang được).",
    "Stops after the current step (an active AI call cannot be interrupted mid-way).",
    "於目前步驟完成後停止（進行中的 AI 呼叫無法中途中斷）。")
add("bg_cancelling", "Đang hủy… sẽ dừng sau bước hiện tại.", "Cancelling… will stop after the current step.",
    "取消中…將於目前步驟後停止。")
add("bg_leave_ok", "Bạn có thể sang màn hình khác; việc này vẫn chạy tiếp.",
    "You can switch to another screen; this will keep running.", "您可以切換至其他畫面，背景工作會繼續執行。")
add("bg_failed", "Việc chạy nền bị lỗi: {err}", "Background task failed: {err}", "背景工作失敗：{err}")
add("bg_cancelled", "Đã hủy ({done}/{total} xong).", "Cancelled ({done}/{total} done).", "已取消（完成 {done}/{total}）。")
add("bg_interrupted", "Việc bị ngắt vì ứng dụng khởi động lại ({done}/{total} xong). Hãy chạy lại.",
    "Interrupted because the app restarted ({done}/{total} done). Please start it again.",
    "因應用程式重新啟動而中斷（完成 {done}/{total}）。請重新執行。")
add("bg_sidebar", "{kind}: {done}/{total} · {time}", "{kind}: {done}/{total} · {time}", "{kind}：{done}/{total} · {time}")
add("bg_open", "Mở →", "Open →", "開啟 →")
# compact review (issue 2)
add("sc_col_match", "Khớp chủ đề", "Topic match", "主題相符")
add("sc_col_tier", "Hạng", "Tier", "等級")
add("sc_col_year", "Năm", "Year", "年份")
add("sc_col_title", "Tên bài", "Title", "篇名")
add("sc_col_journal", "Tạp chí", "Journal", "期刊")
add("sc_col_score", "Điểm", "Score", "分數")
add("sc_keep_btn", "Giữ", "Keep", "保留")   # FB-106: no shortcut letters
add("sc_kept_btn", "Bỏ giữ", "Undo keep", "取消保留")
add("sc_discard_btn", "Bỏ", "Discard", "排除")
add("sc_restore_btn", "Khôi phục", "Restore", "復原")
add("sc_discard_help", "Đánh dấu bỏ qua bài này (gạch ngang trong bảng) rồi đóng cửa sổ.",
    "Mark this paper as discarded (strikethrough in the table) and close the window.",
    "將此論文標記為排除（於表格中加上刪除線）並關閉視窗。")
add("sc_restore_help", "Bỏ đánh dấu bỏ để bài này trở lại trạng thái bình thường.",
    "Remove the discarded mark to restore this paper to normal.",
    "取消排除標記，使此論文恢復正常狀態。")
add("sc_hist_discarded", "Đã đánh dấu bỏ: {title}", "Marked as discarded: {title}", "已標記排除：{title}")
add("sc_hist_restored", "Đã khôi phục: {title}", "Restored: {title}", "已復原：{title}")
add("sc_keep_help", "Giữ bài này rồi đóng cửa sổ; hàng của bài sẽ mờ đi.", "Keep this paper and close the window; its row will be dimmed.",
    "保留此論文並關閉視窗，該列將會變淡。")
add("sc_next_btn", "Bài kế (N)", "Next (N)", "下一篇 (N)")
add("sc_show_more", "Hiện thêm {n} bài", "Show {n} more papers", "再顯示 {n} 篇")
add("sc_draft_motivation", "Tóm tắt Lý do nghiên cứu với AI", "Summarize study rationale with AI", "用 AI 摘要研究動機")
add("sc_drafting_motivation", "Đang nháp Lý do nghiên cứu…", "Drafting study rationale…", "正在草擬研究動機…")
add("sc_draft_empty", "Chưa tạo được nháp Lý do nghiên cứu từ tóm tắt.",
    "Could not draft study rationale from the abstract.", "無法從摘要草擬研究動機。")
add("sc_draft_needs_key", "Thêm API key AI trong Cài đặt để nháp Lý do nghiên cứu.",
    "Add an AI API key in Settings to draft study rationale.", "請在設定中新增 AI API key 以草擬研究動機。")
add("rd_read_all", "Đọc tất cả bài có PDF chưa đọc ({n})", "Read all unread PDFs ({n})", "閱讀所有未讀 PDF（{n}）")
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
    "OpenAlex：引用此論文的文章（Tier 2 以上），被引次數多者優先。一次呼叫，不用 AI。")
add("lr_citing_none", "Chưa thấy bài Tier 2 trở lên nào trích dẫn bài này.", "No Tier 2+ paper cites this one yet.",
    "尚無 Tier 2 以上的論文引用此文。")
add("lr_weak_scout", "3. Tìm bài theo cụm từ này", "3. Scout this phrase", "3. 以此詞組搜尋")
add("lr_weak_scout_help", "Mở Tìm & chọn bài với chủ đề: {topic}", "Opens Scout & Shortlist with the topic: {topic}", "開啟搜尋與篩選，主題：{topic}")
add("lr_filter_on", "Đang chỉ hiện trích dẫn của các bài khác (cho thẻ #{card}).",
    "Showing only the other papers' quotes (for card #{card}).", "僅顯示其他論文的引文（卡片 #{card}）。")
add("lr_filter_off", "Hiện tất cả", "Show all", "顯示全部")
add("lr_add_to_card", "Thêm {n} trích dẫn vào thẻ #{card}", "Add {n} quotes to card #{card}", "將 {n} 則引文加入卡片 #{card}")
# OA fallback (issue 4)
add("rd_oa_try", "Có bản truy cập mở hợp pháp: app thử kho lưu trữ (repository) trước, rồi trang nhà xuất bản.",
    "A legal open-access copy exists: the app tries repositories first, then the publisher.",
    "有合法的開放取用版本：先嘗試典藏庫，再嘗試出版社。")
add("rd_blocked", "Nhà xuất bản không cho app tự tải file. Chỉ cần 2 bước:",
    "The publisher does not let the app download it. Two quick steps:", "出版社不允許程式自動下載。只需兩步：")
add("rd_blocked_help", "Mã lỗi kỹ thuật: {error}. Nhiều nhà xuất bản chặn tải tự động nhưng vẫn mở được trong trình duyệt của bạn.",
    "Technical error code: {error}. Many publishers block automated downloads, though the file opens normally in your browser.",
    "技術錯誤代碼：{error}。許多出版社封鎖自動下載，但您仍可在瀏覽器中正常開啟。")
add("rd_open_browser", "1. Mở PDF trong trình duyệt", "1. Open PDF in browser", "1. 在瀏覽器開啟 PDF")
add("rd_drop_pdf", "2. Thả file PDF đã lưu vào đây", "2. Drop the saved PDF here", "2. 將已下載的 PDF 拖放至此")
add("lr_filter_read", "→ Mở Đọc bài chính", "→ Open Key Paper Reader", "→ 開啟精讀關鍵論文")
# stable extraction (04/12 stability review)
add("rd_repaired", "§ Đã kiểm p.{page} (sửa nhẹ)", "§ Verified p.{page} (minor fix)", "§ 已核對 p.{page}（微調）")
add("rd_likely", "🟠 Có lẽ p.{page} – hãy xác nhận", "🟠 Likely p.{page} – please confirm", "🟠 可能在 p.{page} – 請確認")
add("rd_reextract_help", "Hỏi lại AI (tốn lượt miễn phí; kết quả có thể khác). Bản đọc cũ vẫn được lưu.",
    "Asks the AI again (uses free quota; results may differ). The earlier read stays saved.",
    "再次詢問 AI（消耗免費額度；結果可能不同）。先前的閱讀結果仍會保留。")
add("rd_model", "model: {model}", "model: {model}", "模型：{model}")
add("ev_rd_item_cached", "♻️ {paper}: lấy từ bản đã đọc ({model}), không gọi AI",
    "♻️ {paper}: loaded from the saved read ({model}), no AI call", "♻️ {paper}：載入已儲存的閱讀結果（{model}），未呼叫 AI")

# citation map after the snowball round (KG review 04/12, option 3)
add("sc_map_title", "Bản đồ trích dẫn ({n} bài)", "Citation map ({n} papers)", "引文地圖（{n} 篇）")
add("sc_map_help", "Chấm đậm = bài bạn đã chọn; chấm nhạt = bài Tier 1–2 liên kết với chúng (trích dẫn hoặc được trích dẫn). Trục ngang là năm. Bấm một chấm nhạt để mở thẻ của bài đó.",
    "Dark dots = your picks; light dots = linked Tier 1–2 papers (citing or cited). Horizontal axis is publication year. Click a light dot to open its card.",
    "深色點＝您選的論文；淺色點＝相連的 Tier 1–2 論文（引用或被引用）。橫軸為出版年份。點選淺色點可開啟該論文資訊卡。")
add("sc_map_seeds", "Bài bạn chọn", "Your picks", "您選的論文")
add("sc_map_neigh", "Bài Tier 1–2 liên kết", "Linked Tier 1–2 papers", "相連的 Tier 1–2 論文")
add("sc_map_alt", "Bản đồ trích dẫn: {s} bài bạn chọn và {n} bài Tier 1–2 liên kết, xếp theo năm",
    "Citation map: {s} of your picks and {n} linked Tier 1–2 papers, arranged by year",
    "引文地圖：{s} 篇您選的論文與 {n} 篇相連的 Tier 1–2 論文，依年份排列")
add("sc_map_empty", "Chưa có bài Tier 1–2 nào liên kết với các bài bạn chọn, nên chưa có bản đồ.",
    "No Tier 1–2 papers are linked to your picks yet, so no map is available.",
    "目前沒有與您所選論文相連的 Tier 1–2 論文，因此尚未產生引文地圖。")
add("sc_map_seed_clicked", "Đây là bài bạn đã chọn ở vòng trước.", "This is a paper you selected in the previous round.",
    "這是您在上一輪選取的論文。")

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
add("lr_hyp_empty", "Chưa có giả thuyết ghi cả X và Y.",
    "No hypothesis names both X and Y yet.", "目前沒有同時標明 X 和 Y 的假設。")
add("lr_hyp_old", "{n} giả thuyết được đọc trước khi app ghi X và Y: bấm Đọc lại trong Đọc bài chính để đưa chúng vào.",
    "{n} hypotheses were read before X and Y were recorded: Re-extract those papers on screen 3 to include them.",
    "有 {n} 個假設是在記錄 X 與 Y 之前讀取的：請在第 2 個畫面重新擷取這些論文以納入。")

# ---------------------------------------------------------------- FB-95 / FB-96: idea box + agent team chat (05/12)
# Labels and neutral log lines (ev_*). The persona chat lines (chat_*) are in the block after this one.
add("sc_caption",
    "Kể ý tưởng của bạn bằng lời thường: đội agent LangGraph (Alvin, MiMi, Leo, Bella) bắt xu hướng, tìm trên OpenAlex, xếp hạng theo hạng tạp chí, rồi dừng để bạn chọn bài.",
    "Describe your idea in plain words: a LangGraph agent team (Alvin, MiMi, Leo, Bella) checks the trend, searches OpenAlex, ranks by journal tier, then stops for you to pick papers.",
    "用自己的話描述想法：LangGraph 代理團隊（Alvin、MiMi、Leo、Bella）檢查趨勢、搜尋 OpenAlex、依期刊等級排序，然後停下來讓您挑選論文。")
add("help_page_scout",
    "**1. Tìm & chọn bài**\n\n- Viết **ý tưởng** của bạn (ít nhất 3 từ, tối đa 2.000 ký tự) rồi bấm **Trò chuyện nào!**. Nếu Alvin đề xuất từ khóa, hãy chọn hoặc nhập 1–2 từ khóa rồi xác nhận. Bạn cũng có thể nhập từ khóa tiếng Anh để tìm ngay.\n- **MiMi** xem xu hướng trên OpenAlex và tìm nguồn web khi có Tavily. **Leo** tìm bài trên OpenAlex. **Bella** xếp hạng theo độ liên quan, hạng tạp chí và trích dẫn, rồi phác thảo Lý do nghiên cứu từ tóm tắt.\n- Chọn khoảng năm và hạng tạp chí trong **Thiết lập tìm kiếm**. Bấm vào một dòng để xem bài, chọn **Giữ** rồi lưu các bài đã chọn. Bạn có thể mở lại lượt tìm từ **Lịch sử trò chuyện**.\n- Đóng cửa sổ chat không dừng lượt tìm đang chạy.",
    "**1. Scout & Shortlist**\n\n- Write your **idea** (at least 3 words, up to 2,000 characters) and click **Let's chat!**. If Alvin suggests keywords, select or enter 1–2 keywords and confirm. You can also enter English keywords to search right away.\n- **MiMi** checks trends on OpenAlex and searches web sources when Tavily is set up. **Leo** searches OpenAlex. **Bella** ranks papers by relevance, journal tier, and citations, then drafts the study rationale from the abstract.\n- Set the year range and journal tier in **Search settings**. Click a row to view a paper, click **Keep**, then save your picks. You can reopen past runs in **Chat history**.\n- Closing the chat window does not stop a running search.",
    "**1. 搜尋與篩選**\n\n- 寫下您的**構想**（至少 3 個詞，最多 2,000 字元）後點擊**來聊聊吧！**。若 Alvin 建議關鍵字，請選取或輸入 1–2 個關鍵字並確認；也可直接輸入英文關鍵字立即搜尋。\n- **MiMi** 會在 OpenAlex 檢視趨勢，並於已設定 Tavily 時搜尋網路來源。**Leo** 在 OpenAlex 搜尋論文。**Bella** 依相關性、期刊等級與引用次數排序，並依摘要草擬研究動機。\n- 在**搜尋設定**中選擇年份範圍與期刊等級。點擊任一列即可檢視論文，點選**保留**後儲存所選論文。您隨時可從**對話紀錄**重新開啟先前的搜尋。\n- 關閉對話視窗不會中斷進行中的搜尋。")
add("sc_run", "Trò chuyện nào!", "Let's chat!", "來聊聊吧！")
add("sc_idea_title", "Trò chuyện tìm ý tưởng cùng nhóm trợ lý", "Chat with the assistant team to explore ideas", "與助理團隊討論研究構想")
add("sc_idea_help",
    "Viết điều bạn quan sát hoặc quan tâm, bằng lời của bạn (tối thiểu 3 từ, tối đa 2000 ký tự). Không cần thuật ngữ: Alvin sẽ đổi ý tưởng thành các khái niệm học thuật tiếng Anh và truy vấn OpenAlex.",
    "Write what you observe or care about in your own words (3 words min, 2,000 characters max). No jargon needed: Alvin converts your idea into English academic concepts and OpenAlex queries.",
    "用自己的話寫下您觀察或關心的現象（至少 3 個詞，最多 2,000 字元）。不需專業術語：Alvin 會將構想轉為英文學術概念與 OpenAlex 查詢式。")
add("sc_idea_ph",
    "vd: Tôi thấy nhiều người trẻ không tích cực làm việc nhưng cũng không nghỉ việc; tôi muốn hiểu động lực của họ.",
    "e.g., Many young employees neither engage actively nor quit; I want to understand what drives them.",
    "例如：許多青年員工既不積極投入也不離職，我想了解背後的動機。")
add("sc_idea_words", "{n} / {max} ký tự", "{n} / {max} characters", "{n} / {max} 字元")
add("sc_idea_tip",
    "Mẹo tìm sát: Đối tượng · Hiện tượng/Công cụ · Kết quả quan tâm · Bối cảnh",
    "Tip for sharper results: Target group · Phenomenon/Tool · Outcome of interest · Context",
    "精準搜尋小技巧：研究對象 · 現象／工具 · 關注結果 · 情境")
add("sc_idea_too_short", "Hãy viết ý tưởng dài hơn một chút (ít nhất {min} từ).",
    "Please write a bit more (at least {min} words).", "請再多寫一點構想（至少 {min} 個詞）。")
add("sc_idea_too_long", "Ý tưởng dài quá {max} ký tự: hãy rút gọn lại.", "Your idea exceeds {max} characters: please shorten it.",
    "構想超過 {max} 字元，請精簡內容。")
add("sc_example_1", "Nghỉ việc âm thầm", "Quiet quitting", "安靜離職")
add("sc_example_2", "Chatbot bán hàng", "Sales chatbot", "銷售聊天機器人")
add("sc_example_1_text",
    "Nhiều nhân viên trẻ (Gen Z) làm việc theo mô hình hybrid hiện nay chỉ làm vừa đủ chỉ tiêu chứ không cố gắng thêm nhưng cũng không nghỉ việc. Tôi muốn tìm hiểu nguyên nhân nào dẫn đến hiện tượng này (như kiệt sức hay thiếu công bằng) và phong cách lãnh đạo có giúp giảm bớt tình trạng đó không.",
    "Many young employees (Gen Z) in hybrid work models only meet the bare minimum without going the extra mile, yet they do not quit. I want to understand what drives this phenomenon (such as burnout or unfairness) and whether leadership style helps reduce it.",
    "許多在混合辦公模式下的年輕員工（Z 世代）只做到最低標準、不願額外付出，但也沒有離職。我想了解造成這種現象的原因（例如工作倦怠或不公平感），以及領導風格是否有助於緩解此情況。")
add("sc_example_2_text",
    "Tôi muốn nghiên cứu việc ứng dụng chatbot AI tư vấn trong bán lẻ trực tuyến ảnh hưởng thế nào đến niềm tin và ý định mua hàng của khách hàng, đặc biệt khi họ nhận ra mình đang nói chuyện với AI.",
    "I want to study how using AI advisory chatbots in online retail affects customer trust and purchase intention, especially when customers realize they are talking to an AI.",
    "我想研究線上零售導入 AI 諮詢聊天機器人如何影響顧客信任與購買意願，特別是當顧客察覺自己正在與 AI 對話時。")
add("sc_team_title", "Đội agent của bạn", "Your agent team", "您的代理團隊")
add("sc_you", "Bạn", "You", "您")
add("sc_role_alvin", "Hiểu ý tưởng", "Understand idea", "理解構想")
add("sc_role_mimi", "Xem xu hướng", "Check trends", "檢視趨勢")
add("sc_role_leo", "Tìm bài", "Find papers", "搜尋論文")
add("sc_role_bella", "Tóm tắt & xếp hạng", "Summarize & rank", "摘要與排序")
add("sc_role_user", "Bạn chọn bài", "You pick papers", "您來選文獻")
add("sc_does_alvin", "Hiểu ý tưởng, chia việc, hỏi bạn chọn bài", "Understands your idea, delegates tasks, asks you to pick",
    "理解構想、分派任務、請您挑選論文")
add("sc_does_mimi", "Hiện tượng có thật và đang tăng không?", "Is the phenomenon real and growing?", "這個現象真實且正在成長嗎？")
add("sc_does_leo", "Tìm bài trên OpenAlex", "Searches papers on OpenAlex", "在 OpenAlex 搜尋論文")
add("sc_does_bella", "Bổ sung tóm tắt, nháp Lý do nghiên cứu, xếp hạng", "Fills abstracts, drafts study rationale, ranks papers", "補齊摘要、草擬研究動機、排序論文")
add("sc_options", "Thiết lập tìm kiếm", "Search settings", "搜尋設定")   # FB-99
add("sc_no_llm_idea",
    "Chưa có API key AI: các agent vẫn chạy nhưng tìm theo đúng chữ trong ý tưởng (nên viết bằng tiếng Anh), không có nháp Lý do nghiên cứu.",
    "No AI API key: agents still run by searching the exact words in your idea (write in English), without study rationale drafts.",
    "尚未設定 AI API key：代理仍會執行，但直接以構想字詞搜尋（建議使用英文），且不會產生研究動機草稿。")
add("sc_chat_title", "Trò chuyện cùng nhóm trợ lý", "Chat with the assistant team", "與助理團隊對話")   # FB-103
add("sc_chat_typing", "{name} đang gõ…", "{name} is typing…", "{name} 正在輸入…")
add("sc_chat_see", "Xem {n} bài đề xuất", "View {n} suggested papers", "檢視 {n} 篇推薦論文")
add("sc_chat_close", "Đóng", "Close", "關閉")
add("sc_chat_hide", "Ẩn", "Hide", "隱藏")
add("sc_chat_leave_ok", "Bạn có thể đóng cửa sổ này: các agent vẫn làm tiếp.",
    "You can close this window: the agents will keep working.", "您可以關閉此視窗，代理會繼續執行。")
add("sc_chat_bubble_hint",
    "Trong lúc nhóm trợ lý làm việc, bạn thử lia chuột qua mấy bong bóng để làm chúng nổ cho vui nhé!",
    "While the assistant team works, try sweeping your mouse over the bubbles to pop them for fun!",
    "助理團隊忙碌的同時，試著滑動滑鼠戳破泡泡放鬆一下吧！")
add("sc_chat_replay", "Xem lại cuộc trò chuyện", "Replay conversation", "重看對話")
add("sc_layer_intake", "State · HITL #1", "State · HITL #1", "State · HITL #1")
add("sc_layer_trend_finder", "Tool Node", "Tool Node", "Tool Node")
add("sc_layer_search_openalex", "Conditional Loop", "Conditional Loop", "Conditional Loop")
add("sc_layer_score_and_draft", "Context · 10 abstract", "Context · 10 abstracts", "Context · 10 篇摘要")
add("sc_layer_human_review", "HITL #2 · interrupt()", "HITL #2 · interrupt()", "HITL #2 · interrupt()")
add("sc_node_intake", "Alvin đọc ý tưởng", "Alvin reads your idea", "Alvin 閱讀構想")
add("sc_node_confirm_keywords", "Ghi nhận lựa chọn của bạn", "Recording your choices", "套用您的選擇")
add("sc_node_coordinator", "Alvin điều phối", "Alvin coordinates", "Alvin 協調任務")
add("sc_node_trend_finder", "MiMi bắt xu hướng", "MiMi checks trends", "MiMi 檢視趨勢")
add("ev_sc_idea_received", "Nhận ý tưởng ({words} chữ)", "Idea received ({words} words)", "收到想法（{words} 字）")
add("ev_sc_intake_done", "Đề tài: {title} · khái niệm: {concepts} · {n_queries} truy vấn",
    "Topic: {title} · concepts: {concepts} · {n_queries} queries", "主題：{title} · 概念：{concepts} · {n_queries} 個查詢")
add("ev_sc_intake_fallback", "Không dùng AI: tìm theo chính chữ trong ý tưởng", "No AI: searching the words of the idea",
    "未使用 AI：直接以想法中的字詞搜尋")
add("ev_sc_hand_off", "Alvin giao việc cho {to}", "Alvin hands off to {to}", "Alvin 將工作交給 {to}")
add("ev_sc_hand_off_broaden", "Chỉ {n} bài đạt hạng: Leo nới truy vấn", "Only {n} papers pass the tier: Leo broadens the queries",
    "只有 {n} 篇符合等級：Leo 放寬查詢")
add("ev_sc_ask_user", "Vòng {round}: {n} bài chờ bạn chọn ({t1} bài Tier 1)", "Round {round}: {n} papers wait for you ({t1} Tier 1)",
    "第 {round} 輪：{n} 篇等您挑選（{t1} 篇 Tier 1）")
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
add("ev_sc_rank_done", "Xếp hạng {n} bài: {t1} Tier 1, {t2} Tier 2, {t3} Tier 3", "Ranked {n} papers: {t1} Tier 1, {t2} Tier 2, {t3} Tier 3",
    "已排序 {n} 篇：Tier 1 {t1}、Tier 2 {t2}、Tier 3 {t3}")

# Persona chat lines (FB-96), written by Han's external AI from exports/prompt_scout_chat_persona_lines.md,
# placeholders checked against the event params; the speaker of each key is fixed by AGENT_OF.
add("chat_sc_intake_done",
    "Mình đọc xong ý tưởng của bạn rồi: chủ đề là «{title}», xoay quanh các khái niệm {concepts}, và chuẩn bị sẵn {n_queries} câu tìm kiếm.",
    "I read through your idea: the topic is \"{title}\", covering {concepts}, with {n_queries} search queries ready.",
    "我讀完你的想法了：主題定為「{title}」，涵蓋概念 {concepts}，並準備了 {n_queries} 組搜尋詞。")
add("chat_sc_intake_fallback",
    "Bạn có thể duyệt gợi ý hoặc tự nhập truy vấn trước khi tìm.",
    "Review the suggestions or add your own queries before searching.",
    "搜尋前請審查建議或自行輸入查詢。")
add("chat_sc_queries_user",
    "Mình đã nhận {n} truy vấn. Bạn có thể duyệt hoặc sửa chúng bên dưới.",
    "I received {n} queries. You can review or edit them below.",
    "已收到 {n} 組查詢，請在下方審查或編輯。")
add("chat_sc_keywords_ask",
    "Mình có {n} truy vấn gợi ý. Chọn hoặc nhập truy vấn của bạn trước khi tìm.",
    "I have {n} suggested queries. Select them or enter your own before searching.",
    "目前有 {n} 組建議查詢，搜尋前請選擇或自行輸入。")
add("chat_sc_keywords_chosen",
    "Mình chốt từ khóa: {keywords} ({n_queries} câu tìm kiếm).",
    "I picked the keywords: {keywords} ({n_queries} search queries).",
    "我選定關鍵字：{keywords}（共 {n_queries} 組搜尋詞）。")
add("chat_sc_hand_off_mimi",
    "Đến lượt @{to} nhé: xem giúp mình chủ đề {term} gần đây đang tăng hay chững lại nha.",
    "@{to} is up next: please check whether research on {term} has been growing lately.",
    "交給 @{to} 囉：幫我看看近期 {term} 的研究熱度是不是在上升。")
add("chat_sc_hand_off_leo",
    "Đến lượt @{to} nhé: nhờ cậu dùng {n} câu tìm kiếm này để lọc bài về {term} trên OpenAlex.",
    "Over to you, @{to}: please search OpenAlex for {term} using these {n} queries.",
    "換 @{to} 上場囉：麻煩用這 {n} 組搜尋詞，在 OpenAlex 找找 {term} 的論文。")
add("chat_sc_hand_off_bella",
    "Nhờ @{to} biên tập giúp mình {n} bài vừa lọc được: kiểm tra tóm tắt, tóm tắt động lực nghiên cứu và sắp xếp theo hạng tạp chí nhé.",
    "@{to}, could you edit and organize these {n} papers—fill missing paper summaries, summarize study rationale, and sort by journal tier?",
    "@{to}，麻煩幫我們整理這 {n} 篇論文：補齊摘要、摘要研究原因，並依期刊等級排好。")
add("chat_sc_hand_off_leo_snow",
    "@{to} ơi, nhờ cậu tìm thêm từ trích dẫn từ {n} bài bạn vừa giữ nhé.",
    "@{to}, please expand the search using citations from the {n} papers you kept.",
    "@{to}，麻煩從你保留的這 {n} 篇論文出發，幫我做引文拓展。")
add("chat_sc_hand_off_broaden",
    "Mới có {n} bài đạt hạng tạp chí (chưa đủ {min_found} bài). @{to} ơi, nhờ cậu nới nhẹ câu tìm kiếm thêm đúng 1 lần nữa rồi dừng nhé.",
    "Only {n} papers passed the journal tier filter (fewer than {min_found}). @{to}, please broaden the search once more and then stop.",
    "目前只有 {n} 篇符合期刊等級（未滿 {min_found} 篇）。@{to}，麻煩放寬條件再找一次就好。")
add("chat_sc_ask_user",
    "Vòng {round} đã sẵn sàng với {n} bài ({t1} bài Tier 1)! Chưa bài nào được lưu tự động đâu — mời bạn xem bảng và chọn bài muốn giữ nhé.",
    "Round {round} is ready with {n} papers ({t1} in Tier 1)! Nothing is saved automatically—please review the table and pick the ones to keep.",
    "第 {round} 輪已備妥 {n} 篇論文（含 {t1} 篇 Tier 1）！系統不會自動存檔，請審閱表格並挑選想保留的論文。")
add("chat_sc_wrap_up",
    "Tuyệt, mình đang lưu {n} bài bạn đã chọn vào danh sách rút gọn.",
    "Great, I am saving the {n} papers you kept to your shortlist.",
    "好的，我正在把你保留的 {n} 篇論文存入候選清單。")
add("chat_sc_saved",
    "Đã lưu {n} bài vào danh sách rồi nhé! Bạn sang Đọc bài chính để kiểm chứng chi tiết từng bài nha 🐨",
    "All {n} papers are saved in your shortlist! Ready for you to dive in with Key Paper Reader 🐨",
    "這 {n} 篇已存進清單！接下來就到「精讀關鍵論文」吧 🐨")
add("chat_sc_trend_papers",
    "Mình vừa tra số bài thật trên OpenAlex (không đoán mò đâu nha): {term} từ {n0} bài ({y0}) lên {n1} bài ({y1}), thay đổi {growth:+d}% 🐱",
    "I checked actual paper counts on OpenAlex (no guessing!): {term} went from {n0} papers ({y0}) to {n1} ({y1}), {growth:+d}% 🐱",
    "我剛查了 OpenAlex 的真實篇數（絕非猜測！）：{term} 從 {y0} 年 {n0} 篇變為 {y1} 年 {n1} 篇（{growth:+d}%）🐱")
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
    "Vì lượt đầu còn ít bài đạt hạng tạp chí, mình nới nhẹ câu tìm kiếm ({n} câu) trên OpenAlex thêm đúng 1 lần này thôi rồi dừng 🐧",
    "Since the first pass found too few ranked papers, I am broadening the OpenAlex search ({n} queries) just this once before stopping 🐧",
    "因為第一輪符合期刊等級的論文較少，我用 {n} 組較寬的搜尋詞在 OpenAlex 再找這一次就停 🐧")
add("chat_sc_search_done",
    "Tìm xong trên OpenAlex: {returned} kết quả, lọc trùng còn {unique} bài, {after_tier} bài đạt hạng tạp chí — đã đủ bài nên không cần tìm mở rộng thêm, mình chọn {shown} bài đầu nhé 🐧",
    "OpenAlex search done: {returned} hits, {unique} unique papers, {after_tier} pass the journal tier — enough papers, so no broader retry needed; showing the top {shown} 🐧",
    "OpenAlex 搜尋完成：{returned} 筆去重後剩 {unique} 篇，{after_tier} 篇符合期刊等級——數量足夠不必再放寬重找，先呈上 {shown} 篇 🐧")
add("chat_sc_search_done_low",
    "Lượt đầu trên OpenAlex có {returned} kết quả ({unique} bài không trùng), nhưng chỉ {after_tier} bài đạt hạng tạp chí (cần ít nhất {min_found}) nên mình sẽ thử mở rộng tìm thêm 1 lần nhé 🐧",
    "First OpenAlex pass returned {returned} results ({unique} unique papers), but only {after_tier} met the journal tier (need at least {min_found}), so I'll broaden the search once 🐧",
    "OpenAlex 第一輪找到 {returned} 筆結果（{unique} 篇不重複），但僅 {after_tier} 篇符合期刊等級（至少需 {min_found} 篇），我會放寬條件再搜尋一次 🐧")
add("chat_sc_search_done_broad",
    "Sau lượt tìm mở rộng trên OpenAlex: tổng {returned} kết quả, lọc trùng còn {unique} bài, {after_tier} bài đạt hạng tạp chí — mình dừng vòng lặp tìm kiếm và gửi {shown} bài tốt nhất nhé 🐧",
    "After broadening the OpenAlex search: {returned} total results, {unique} unique papers, {after_tier} meet the journal tier — stopping the search loop and sending the top {shown} papers 🐧",
    "放寬 OpenAlex 搜尋條件後：共 {returned} 筆結果，去重剩 {unique} 篇，{after_tier} 篇符合期刊等級——搜尋迴圈結束，為您送上最相關的 {shown} 篇論文 🐧")
add("chat_sc_search_done_stop",
    "Tìm trên OpenAlex được {returned} kết quả ({unique} bài không trùng), {after_tier} bài đạt hạng tạp chí — không còn biến thể mở rộng an toàn nên mình giữ nguyên {shown} bài này nhé 🐧",
    "OpenAlex returned {returned} results ({unique} unique papers), with {after_tier} meeting the journal tier — no safe broader variants left, so I'm keeping these {shown} papers 🐧",
    "OpenAlex 找到 {returned} 筆結果（{unique} 篇不重複），{after_tier} 篇符合期刊等級——已無更安全的放寬變體，因此保留這 {shown} 篇論文 🐧")
add("chat_sc_abstracts_filled",
    "Mình vừa tra Crossref và bổ sung thêm được {found} tóm tắt bị thiếu cho đủ thông tin rồi nhé!",
    "I just checked Crossref and filled in {found} missing paper summaries so you have fuller details!",
    "我剛查了 Crossref 並補齊了 {found} 篇缺少的摘要，資訊更完整囉！")
add("chat_sc_drafts_done",
    "Mình đọc từng tóm tắt thật (không tự suy diễn ngoài bài) và viết nháp xong Lý do nghiên cứu cho {n}/{of} bài đầu tiên! 🐝",
    "Reading only each paper’s own summary, I drafted the study rationale summary for {n} of {of} top papers! 🐝",
    "我只依據每篇論文的真實摘要（不憑空推測），為前 {of} 篇中的 {n} 篇寫好研究原因草稿囉！🐝")
add("chat_sc_drafts_failed",
    "AI tạm thời chưa viết nháp Lý do nghiên cứu được ({err}), nhưng bạn vẫn xem bảng và duyệt bài bình thường nhé.",
    "The AI could not draft study rationale summaries right now ({err}), though you can still review the papers normally.",
    "AI 暫時無法草擬研究原因（{err}），但你還是可以直接審閱論文清單喔。")
add("chat_sc_drafts_skipped",
    "Chưa có khóa AI nên mình tạm bỏ qua {n} bản nháp Lý do nghiên cứu nhé.",
    "No AI key is set, so I skipped drafting study rationale for {n} papers.",
    "尚未設定 AI 金鑰，這 {n} 篇的研究原因草稿就先跳過囉。")
add("chat_sc_rank_done",
    "Xếp hạng xong {n} bài rồi nè: có {t1} bài Tier 1, {t2} bài Tier 2 và {t3} bài Tier 3! 🐝",
    "Ranked all {n} papers: {t1} Tier 1 papers, {t2} Tier 2, and {t3} Tier 3! 🐝",
    "{n} 篇排序完成：{t1} 篇 Tier 1 論文、{t2} 篇 Tier 2、{t3} 篇 Tier 3！🐝")
add("chat_sc_review_done",
    "Mình đã duyệt xong vòng {round} và giữ lại {kept}/{shown} bài để đọc kỹ.",
    "I finished round {round} and kept {kept} of {shown} papers.",
    "我審完第 {round} 輪，從 {shown} 篇裡保留了 {kept} 篇。")
add("chat_sc_snowball_done",
    "Từ {seeds} bài bạn giữ, mình lần theo trích dẫn thấy {found} bài liên quan, gồm {linked} bài nối chặt và chọn hiện {shown} bài 🐧",
    "From your {seeds} kept papers, I followed the citations and found {found} linked papers, {linked} strongly linked, with {shown} shown 🐧",
    "從你保留的 {seeds} 篇出發，透過引文找到 {found} 篇相關文獻。其中 {linked} 篇高度關聯，已列出 {shown} 篇 🐧")

# FB-97 (Hân 05/12): topic anchor and off-topic papers
add("sc_badge_off_topic", "Lệch chủ đề", "Off-topic", "偏離主題")
add("ev_sc_topic_low", "Chỉ {on_topic}/{shown} bài có \"{anchor}\" trong tên bài hoặc tóm tắt; các bài còn lại bị đánh dấu lệch chủ đề",
    "Only {on_topic}/{shown} papers mention \"{anchor}\" in the title or paper summary; the others are marked off-topic",
    "僅 {on_topic}/{shown} 篇的標題或摘要提到「{anchor}」；其餘標為偏離主題")
add("chat_sc_topic_low",
    "Nói thật nhé: chỉ {on_topic}/{shown} bài nhắc đúng \"{anchor}\" trong tên bài hoặc tóm tắt. Mình xếp các bài đó lên đầu, bài còn lại gắn nhãn Lệch chủ đề 🐧",
    "Honest note: only {on_topic}/{shown} papers mention \"{anchor}\" in the title or paper summary. I put them first and tagged the rest Off-topic 🐧",
    "老實說：只有 {on_topic}/{shown} 篇在標題或摘要提到「{anchor}」。我把它們排在前面，其餘標為偏離主題 🐧")

# FB-98..FB-112 (Hân 05/12, Screen 1 batch 2, spec docs/specs/archive/scout-ux-2.md)
add("sc_close_btn", "Đóng", "Close", "關閉")
add("sc_pop_title", "Thông tin bài báo", "Paper details", "論文資訊")
add("sc_topic_match", "Khớp chủ đề {p}%", "Topic match {p}%", "主題相符 {p}%")
add("sc_not_scored", "Chưa chấm (cần API key AI)", "Not scored (needs AI API key)", "尚未評分（需 AI API key）")
add("sc_translate", "Dịch sang tiếng Việt", "Translate", "翻譯成繁體中文")
add("sc_show_original", "Xem bản gốc tiếng Anh", "Show English original", "檢視英文原文")
add("sc_translating", "Đang dịch…", "Translating…", "翻譯中…")
add("sc_translate_fail", "Chưa dịch được ({err}). Bản tiếng Anh vẫn ở trên.", "Could not translate ({err}). The English text is above.",
    "無法翻譯（{err}）。英文原文在上方。")
add("sc_filter_title", "Lọc dữ liệu", "Filter data", "篩選資料")
add("sc_f_years", "Năm xuất bản", "Publication years", "出版年份")
add("sc_f_tier", "Hạng tạp chí tối thiểu", "Minimum journal tier", "最低期刊等級")
add("sc_f_abstract", "Có tóm tắt", "Has abstract", "有摘要")
add("sc_f_on_topic", "Chỉ bài đúng chủ đề", "On-topic only", "僅顯示符合主題")
add("sc_f_count", "{n}/{total} bài", "{n}/{total} papers", "{n}/{total} 篇")
add("sc_f_reset", "Bỏ lọc", "Clear filters", "清除篩選")
add("sc_f_empty", "Không còn bài nào khớp bộ lọc.", "No papers match the filters.", "沒有符合篩選條件的論文。")
add("sc_hist_view", "Đang xem lại **{name}**. Lượt này đã xong: bấm Giữ sẽ thêm bài thẳng vào danh sách đã chọn.",
    "Viewing **{name}** again. This run is finished: clicking Keep adds the paper straight to your shortlist.",
    "正在檢視 **{name}**。此輪搜尋已完成：點擊「保留」會直接將論文加入候選清單。")
add("sc_hist_added", "Đã thêm vào danh sách đã chọn: {title}", "Added to shortlist: {title}", "已加入候選清單：{title}")
add("sc_hist_removed", "Đã bỏ khỏi danh sách đã chọn: {title}", "Removed from shortlist: {title}", "已從候選清單移除：{title}")
add("sc_unkeep_btn", "Bỏ giữ", "Undo keep", "取消保留")
add("sc_translated_note", "Bản dịch của AI (Lý do nghiên cứu & Tóm tắt).", "AI translation (Study rationale & Abstract).", "AI 翻譯（研究動機與摘要）。")
add("sc_hist_page_caption", "Xem lại các lượt trò chuyện đã lưu, mở lại bảng duyệt hoặc kiểm tra bài mới xuất bản.",
    "Browse saved chats, reopen any review table, or check for newly published papers.",
    "瀏覽已儲存的搜尋紀錄、重新開啟審閱表格，或檢查新發表的論文。")
add("sc_zi_page_caption", "Kết nối thư viện Zotero trên máy để nhập bài trực tiếp vào danh sách chọn.",
    "Connect your local Zotero library to import papers directly into your shortlist.",
    "連線本機 Zotero 書目庫，將論文直接匯入候選清單。")
add("sc_matched", "Khớp với: {terms}", "Matched: {terms}", "符合關鍵字：{terms}")
add("sc_off_topic_note", "Bài này không có từ khóa chính của bạn trong tên bài hay tóm tắt, nên được xếp sau các bài đúng chủ đề.",
    "This paper does not contain your main keywords in its title or abstract, so it is ranked below on-topic papers.",
    "這篇論文的標題與摘要皆未包含您的主要關鍵字，因此排在符合主題的論文之後。")
add("sc_hist_back", "Về ô ý tưởng", "Back to idea input", "返回構想輸入框")
add("pf_hist_btn", "Xem lịch sử trò chuyện", "View chat history", "檢視對話紀錄")
add("pf_hist_title", "Lịch sử trò chuyện", "Chat history", "對話紀錄")
add("pf_hist_help", "Mỗi lượt trò chuyện được lưu kèm bảng bài đề xuất. Bấm \"Mở bảng kết quả\" để mở lại bảng đó.",
    "Each conversation is saved with its suggested papers table. Click \"Open results\" to reopen it.",
    "每次對話都會連同推薦論文表一併儲存。點擊「開啟結果表」即可重新檢視。")
add("pf_hist_range", "Khoảng ngày", "Date range", "日期範圍")
add("pf_hist_name", "Lượt tìm ngày {d} tháng {m} năm {y} lúc {hm} ({kw})", "Search on {d}/{m}/{y} at {hm} ({kw})",
    "{y}年{m}月{d}日 {hm} 搜尋（{kw}）")
add("pf_hist_open", "Mở bảng kết quả", "Open results", "開啟結果表")
add("pf_hist_running", "Chờ bạn duyệt", "Awaiting your review", "等待您審閱")
add("pf_hist_done", "Đã xong", "Done", "已完成")
add("pf_hist_counts", "{shown} bài đề xuất · {kept} bài đã giữ", "{shown} suggested · {kept} kept", "{shown} 篇推薦 · {kept} 篇已保留")
add("pf_hist_none", "Không có lượt tìm nào trong khoảng ngày này.", "No searches found in this date range.", "此日期範圍內沒有搜尋紀錄。")
add("pf_hist_missing", "Không còn bảng kết quả của lượt này.", "The results table for this run is no longer available.", "此輪搜尋的結果表已不存在。")

# UX-3 item 10: LLM error codes + Retry / Add backup key
add("llm_err_rate_limit_minute",
    "Khóa AI đang chạm giới hạn theo phút (429/503). Đợi khoảng 1 phút rồi bấm Thử lại, hoặc thêm Khóa dự phòng.",
    "The AI key hit its per-minute limit (429/503). Wait about a minute and press Retry, or add a backup key.",
    "AI 金鑰已達每分鐘上限（429/503）。請等待約 1 分鐘後按重試，或新增備用金鑰。")
add("llm_err_quota_daily_or_credit",
    "Khóa AI đã hết hạn mức hôm nay hoặc hết credit (429/402). Đợi sang ngày mai hoặc thêm Khóa dự phòng.",
    "The AI key ran out of today's quota or credits (429/402). Wait until tomorrow or add a backup key.",
    "AI 金鑰今日額度或點數已用完（429/402）。請明天再試或新增備用金鑰。")
add("llm_err_auth_invalid",
    "Khóa AI không hợp lệ hoặc bị thu hồi (401/403). Hãy kiểm tra lại trong Cài đặt hoặc thêm Khóa dự phòng.",
    "The AI key is invalid or revoked (401/403). Check it in Settings or add a backup key.",
    "AI 金鑰無效或已被撤銷（401/403）。請在「設定」檢查，或新增備用金鑰。")
add("llm_err_network_error",
    "Không kết nối được máy chủ AI (mạng chậm hoặc hết thời gian chờ). Kiểm tra mạng rồi bấm Thử lại.",
    "Could not reach the AI server (network error or timeout). Check your connection and press Retry.",
    "無法連線至 AI 伺服器（網路異常或逾時）。請檢查網路後按重試。")
add("llm_err_other",
    "AI chưa trả về kết quả hợp lệ lần này. Bạn có thể bấm Thử lại hoặc thêm Khóa dự phòng.",
    "The AI did not return a usable answer this time. You can press Retry or add a backup key.",
    "AI 此次未回傳有效結果。您可以按重試或新增備用金鑰。")
add("llm_where_intake",
    "Alvin chưa gọi được AI để phân tích ý tưởng nên đang tìm theo từ khóa gốc — bảng kết quả OpenAlex vẫn giữ nguyên.",
    "Alvin could not reach the AI to analyze your idea, so the search used your raw words — the OpenAlex table is still here.",
    "Alvin 無法連線 AI 分析想法，因此先以原始字詞搜尋——OpenAlex 結果表仍完整保留。")
add("llm_where_drafts",
    "Bella chưa gọi được AI để nháp Lý do nghiên cứu — bảng kết quả OpenAlex vẫn giữ nguyên để bạn duyệt.",
    "Bella could not reach the AI to draft study rationales — the OpenAlex table is still here for you to review.",
    "Bella 無法連線 AI 草擬研究原因——OpenAlex 結果表仍完整保留供您審閱。")
add("llm_retry", "Thử lại", "Retry", "重試")
add("llm_add_backup", "Thêm Khóa dự phòng", "Add Backup key", "新增備用金鑰")

# Section 12 (HITL #1 confirm_keywords + Tier 2 LangGraph trace tags)
add("ev_sc_keywords_ask", "Alvin gợi ý {n} từ khóa tiếng Anh: {options}",
    "Alvin suggested {n} English keywords: {options}", "Alvin 建議了 {n} 個英文關鍵字：{options}")
add("ev_sc_keywords_chosen", "Bạn chốt {n} từ khóa: {keywords} ({n_queries} truy vấn)",
    "You confirmed {n} keywords: {keywords} ({n_queries} queries)", "您確認了 {n} 個關鍵字：{keywords}（{n_queries} 組查詢）")
add("sc_kw_title", "Chọn truy vấn tiếng Anh để tìm bài (HITL #1)",
    "Choose English queries to search (HITL #1)", "選擇英文搜尋查詢（HITL #1）")
add("sc_kw_core", "Ý chính, tìm riêng một mình (rộng nhất).", "Core topic on its own (broadest).",
    "僅核心主題（範圍最廣）。")
add("sc_kw_adds", "Hẹp hơn: ý chính kèm thêm \"{extra}\".", "Narrower: core topic plus \"{extra}\".",
    "較精確：核心主題加上「{extra}」。")
add("sc_kw_other", "Cách gọi hoặc góc nhìn khác với ý đầu.", "Alternative term or angle from the first query.",
    "與第一組不同的用語或研究角度。")
add("sc_kw_group", "Cụm từ chung: {phrase}", "Shared phrase: {phrase}", "共同詞組：{phrase}")
add("sc_kw_group_core", "Chỉ tìm cụm từ chung", "Search shared phrase only", "僅搜尋共同詞組")
add("sc_kw_final", "Truy vấn sẽ tìm (từ 1 đến {max} dòng, có thể sửa)",
    "Queries to run (1–{max} lines, editable)", "即將執行的查詢（1 至 {max} 行，可編輯）")
add("sc_kw_none", "Chưa có gợi ý tự động. Hãy nhập truy vấn tiếng Anh vào ô bên phải.",
    "No automatic suggestions yet. Enter English queries in the box on the right.", "尚無自動建議。請在右側輸入英文查詢詞。")
add("sc_wider", "Tìm rộng hơn", "Broaden search", "擴大搜尋")
add("sc_wider_help", "Chỉ {n} bài qua bộ lọc (ít hơn {min}). Bạn sẽ được xem và sửa các truy vấn rộng hơn trước khi tìm.",
    "Only {n} papers passed the filter (fewer than {min}). You can review and edit broader queries before running.",
    "僅 {n} 篇通過篩選（少於 {min} 篇）。執行前您可以檢視並修改較寬鬆的查詢詞。")
add("sc_kw_help", "Chọn tối thiểu 1, tối đa 2 từ khóa (gồm cả từ bấm chọn và từ bạn tự gõ bằng tiếng Anh).",
    "Pick at least 1 and at most 2 keywords in total (suggested pills plus any custom English keyword you type).",
    "請選擇最少 1 個、最多 2 個英文關鍵字（包含點選項目與自行輸入的詞）。")
add("sc_kw_pills", "Từ khóa gợi ý từ ý tưởng của bạn", "Suggested keywords from your idea", "依您的想法建議的關鍵字")
add("sc_kw_custom", "Hoặc tự gõ thêm từ khóa tiếng Anh (tùy chọn, phân tách bằng dấu phẩy)",
    "Or type your own English keyword (optional, comma-separated)", "或自行輸入英文關鍵字（選填，以逗號分隔）")
add("sc_kw_custom_ph", "Ví dụ: quiet quitting", "e.g. quiet quitting", "例如：quiet quitting")
add("sc_kw_need_one", "Hãy chọn hoặc gõ ít nhất 1 từ khóa tiếng Anh để tiếp tục.",
    "Please pick or type at least 1 English keyword to continue.", "請至少挑選或輸入 1 個英文關鍵字以繼續。")
add("sc_kw_too_many", "Đang có {n} truy vấn: giữ tối đa {max} truy vấn cho một lượt tìm.",
    "{n} queries entered: keep at most {max} per search.", "目前已輸入 {n} 組查詢：單次搜尋最多保留 {max} 組。")
add("sc_kw_selected", "Đang chọn ({n}/{max}): {kw}", "Selected ({n}/{max}): {kw}", "已選（{n}/{max}）：{kw}")
add("sc_kw_confirm", "Xác nhận & tìm bài", "Confirm & search", "確認並搜尋")
add("sc_kw_banner", "Đội agent đang tạm dừng ở **HITL #1** để chờ bạn chốt truy vấn tiếng Anh trước khi tìm bài.",
    "The agent team is paused at **HITL #1**, waiting for you to confirm the English queries before searching.",
    "代理團隊正暫停於 **HITL #1**，等待您確認英文查詢詞後再開始搜尋。")
add("sc_kw_open_btn", "Chọn truy vấn trong hộp trò chuyện", "Choose queries in chat", "在對話視窗挑選查詢")

# Tier 2 LangGraph trace chips (always visible under each bubble)
add("trace_idea", "START → State[idea] · đầu vào người dùng",
    "START → State[idea] · user input", "START → State[idea] · 使用者輸入")
add("trace_sc_intake_done", "Node: intake · LLM(IdeaPlan) → State[anchor, queries={n_queries}]",
    "Node: intake · LLM(IdeaPlan) → State[anchor, queries={n_queries}]",
    "Node: intake · LLM(IdeaPlan) → State[anchor, queries={n_queries}]")
add("trace_sc_intake_fallback", "Node: intake · fallback (không gọi LLM) → State[queries]",
    "Node: intake · fallback (no LLM) → State[queries]",
    "Node: intake · fallback（未呼叫 LLM）→ State[queries]")
add("trace_sc_queries_user", "Node: intake · State[queries={n}] giữ nguyên từ đầu vào",
    "Node: intake · State[queries={n}] kept from caller",
    "Node: intake · State[queries={n}] 保留輸入查詢")
add("trace_sc_keywords_ask", "Node: confirm_keywords · HITL #1 · interrupt() · SQLite checkpoint",
    "Node: confirm_keywords · HITL #1 · interrupt() · SQLite checkpoint",
    "Node: confirm_keywords · HITL #1 · interrupt() · SQLite checkpoint")
add("trace_sc_keywords_chosen", "Command(resume) · HITL #1 → build_anchored_queries({n_queries})",
    "Command(resume) · HITL #1 → build_anchored_queries({n_queries})",
    "Command(resume) · HITL #1 → build_anchored_queries({n_queries})")
add("trace_sc_hand_off_mimi", "Node: coordinator · route(state) → trend_finder (Python thuần)",
    "Node: coordinator · route(state) → trend_finder (pure Python)",
    "Node: coordinator · route(state) → trend_finder（純 Python）")
add("trace_sc_hand_off_leo", "Node: coordinator · route(state) → search_openalex ({n} queries)",
    "Node: coordinator · route(state) → search_openalex ({n} queries)",
    "Node: coordinator · route(state) → search_openalex（{n} 組查詢）")
add("trace_sc_hand_off_broaden", "Node: coordinator · Conditional Loop (after_tier={n} < {min_found}) → search_openalex",
    "Node: coordinator · Conditional Loop (after_tier={n} < {min_found}) → search_openalex",
    "Node: coordinator · Conditional Loop (after_tier={n} < {min_found}) → search_openalex")
add("trace_sc_hand_off_bella", "Node: coordinator · route(state) → score_and_draft ({n} bài)",
    "Node: coordinator · route(state) → score_and_draft ({n} papers)",
    "Node: coordinator · route(state) → score_and_draft（{n} 篇）")
add("trace_sc_hand_off_leo_snow", "Node: coordinator · route(state) → snowball ({n} seeds)",
    "Node: coordinator · route(state) → snowball ({n} seeds)",
    "Node: coordinator · route(state) → snowball（{n} 篇種子）")
add("trace_sc_ask_user", "Node: human_review · HITL #2 · interrupt() · chờ duyệt {n} bài",
    "Node: human_review · HITL #2 · interrupt() · {n} papers awaiting review",
    "Node: human_review · HITL #2 · interrupt() · 等待審閱 {n} 篇")
add("trace_sc_wrap_up", "Node: coordinator · route(state) → persist_library ({n} bài)",
    "Node: coordinator · route(state) → persist_library ({n} papers)",
    "Node: coordinator · route(state) → persist_library（{n} 篇）")
add("trace_sc_trend_papers", "Node: trend_finder · Tool: OpenAlex group_by(publication_year)",
    "Node: trend_finder · Tool: OpenAlex group_by(publication_year)",
    "Node: trend_finder · Tool: OpenAlex group_by(publication_year)")
add("trace_sc_trend_level", "Node: trend_finder · State[trend.level] cập nhật",
    "Node: trend_finder · State[trend.level] updated",
    "Node: trend_finder · 更新 State[trend.level]")
add("trace_sc_trend_news", "Node: trend_finder · Tool: GDELT timeline",
    "Node: trend_finder · Tool: GDELT timeline",
    "Node: trend_finder · Tool: GDELT timeline")
add("trace_sc_trend_web", "Node: trend_finder · Tool: Tavily search",
    "Node: trend_finder · Tool: Tavily search",
    "Node: trend_finder · Tool: Tavily search")
add("trace_sc_search_broaden", "Node: search_openalex · Conditional Loop retry #1 ({n} queries)",
    "Node: search_openalex · Conditional Loop retry #1 ({n} queries)",
    "Node: search_openalex · Conditional Loop 第 1 次重試（{n} 組查詢）")
add("trace_sc_search_done", "Node: search_openalex · Tool: OpenAlex /works → State[shown={shown}, after_tier={after_tier}]",
    "Node: search_openalex · Tool: OpenAlex /works → State[shown={shown}, after_tier={after_tier}]",
    "Node: search_openalex · Tool: OpenAlex /works → State[shown={shown}, after_tier={after_tier}]")
add("trace_sc_topic_low", "Node: search_openalex · compute_topic_match ({on_topic}/{shown} on-topic)",
    "Node: search_openalex · compute_topic_match ({on_topic}/{shown} on-topic)",
    "Node: search_openalex · compute_topic_match（{on_topic}/{shown} 符合主題）")
add("trace_sc_abstracts_filled", "Node: score_and_draft · Tool: Crossref REST ({found} abstract)",
    "Node: score_and_draft · Tool: Crossref REST ({found} abstracts)",
    "Node: score_and_draft · Tool: Crossref REST（補齊 {found} 篇摘要）")
add("trace_sc_drafts", "Node: score_and_draft · Context: chỉ truyền abstract (≤10 bài) → LLM(Drafts: Motivation)",
    "Node: score_and_draft · Context: abstract-only (≤10 papers) → LLM(Drafts: Motivation)",
    "Node: score_and_draft · Context：僅傳入摘要（≤10 篇）→ LLM(Drafts: Motivation)")
add("trace_sc_rank_done", "Node: score_and_draft · xếp hạng hạng tạp chí & độ khớp → State[shown={n}]",
    "Node: score_and_draft · tier + relevance ranking → State[shown={n}]",
    "Node: score_and_draft · 期刊等級與相關度排序 → State[shown={n}]")
add("trace_sc_review_done", "Command(resume) · HITL #2 · State[kept={kept}/{shown}]",
    "Command(resume) · HITL #2 · State[kept={kept}/{shown}]",
    "Command(resume) · HITL #2 · State[kept={kept}/{shown}]")
add("trace_sc_snowball_done", "Node: snowball · Tool: OpenAlex citations ({seeds} seeds → {shown} bài)",
    "Node: snowball · Tool: OpenAlex citations ({seeds} seeds → {shown} papers)",
    "Node: snowball · Tool: OpenAlex citations（{seeds} 篇種子 → {shown} 篇）")
add("trace_sc_saved", "Node: persist_library → SQLite shortlist ({n} bài) → END",
    "Node: persist_library → SQLite shortlist ({n} papers) → END",
    "Node: persist_library → SQLite 候選清單（{n} 篇）→ END")


# Library Package 2
add("nav_scout_library", "2. Thư viện", "2. Library", "2. 文獻庫")
add("ls_help", "**2. Thư viện**\n\nTổ chức bài đã lưu từ Bước 1: Tìm & chọn bài vào dự án, gắn PDF và theo dõi tiến độ đọc. Bấm thẻ số liệu để lọc nhanh. Bấm lại thẻ đang chọn để bỏ lọc.", "**2. Library**\n\nOrganize papers saved from Step 1: Scout & Shortlist into projects, attach PDFs, and track reading progress. Click a metric card to filter, and click it again to clear.", "**2. 文獻庫**\n\n將步驟 1「搜尋與篩選」儲存的論文歸類至專案、附加 PDF 並追蹤閱讀進度。點擊指標卡即可快速篩選，再點一次可取消篩選。")
add("ls_create", "Tạo dự án mới", "New project", "新增專案")
add("ls_rename", "Đổi tên", "Rename", "重新命名")
add("ls_rename_help", "Tên thư mục trên máy vẫn giữ nguyên để tránh lỗi khi file đang mở.", "The local folder keeps its original name to avoid errors when files are open.", "本機資料夾會保留原名，以免檔案開啟時發生錯誤。")
add("ls_project_name", "Tên dự án", "Project name", "專案名稱")
add("ls_save", "Lưu", "Save", "儲存")
add("ls_created", "Đã tạo dự án.", "Project created.", "已建立專案。")
add("ls_renamed", "Đã đổi tên dự án.", "Project renamed.", "已重新命名專案。")
add("ls_project_count", "Số dự án", "Projects", "專案數")
add("ls_inbox_count", "Chưa xếp dự án", "Unsorted", "未分類")
add("ls_missing_pdf_count", "Thiếu file PDF", "Missing PDF", "缺少 PDF")
add("ls_ready_to_read_count", "Sẵn sàng đọc", "Ready to read", "可開始閱讀")
add("ls_clear_quick", "Bỏ lọc nhanh", "Clear quick filter", "清除快速篩選")
add("ls_documents", "Dự án & Tài liệu", "Projects & Papers", "專案與論文")
add("ls_snowball_tab", "Mở rộng trích dẫn", "Expand citations", "引文拓展")
add("ls_sb_inbox", "Chọn dự án để tìm trích dẫn từ các bài trong dự án.", "Select a project to explore citations from its papers.", "請選擇專案，以從其中論文探索引文。")
add("ls_sb_select_project", "Chọn dự án để tiếp tục.", "Select a project to continue.", "請選擇專案以繼續。")
add("ls_sb_empty_project", "Dự án chưa có bài. Hãy gán bài vào dự án để chọn hạt giống.", "This project has no papers yet. Assign papers to select seeds.", "此專案尚無論文，請先將論文歸入專案再選取種子文獻。")
add("ls_sb_seeds", "Bài hạt giống (1–5)", "Seed papers (1–5)", "種子文獻（1–5 篇）")
add("ls_sb_direction", "Chiều", "Direction", "方向")
add("ls_sb_mode_backward", "Bài trước đó", "Earlier works", "參考文獻（較早）")
add("ls_sb_mode_forward", "Bài mới hơn", "Later works", "施引文獻（較新）")
add("ls_sb_mode_both", "Cả hai chiều", "Both directions", "雙向拓展")
add("ls_sb_backward", "Bài trước đó", "Earlier works", "參考文獻（較早）")
add("ls_sb_forward", "Bài mới hơn", "Later works", "施引文獻（較新）")
add("ls_sb_both", "Cả hai chiều", "Both directions", "雙向拓展")
add("ls_sb_run", "Tìm trích dẫn", "Find citations", "搜尋引文")
add("ls_sb_running", "Đang tìm bài qua OpenAlex…", "Searching papers on OpenAlex…", "正在 OpenAlex 搜尋論文…")
add("ls_sb_no_key", "Hãy thêm API key OpenAlex trong Cài đặt.", "Please add an OpenAlex API key in Settings.", "請在設定中新增 OpenAlex API key。")
add("ls_sb_api_error", "Không thể hoàn tất tìm kiếm trên OpenAlex. Hãy thử lại.", "Could not complete the OpenAlex search. Please try again.", "無法完成 OpenAlex 搜尋，請重試。")
add("ls_sb_skipped", "Đã bỏ qua bài thiếu định danh hoặc không tìm thấy trên OpenAlex ({names}).", "Skipped papers missing an identifier or not found on OpenAlex ({names}).", "已略過缺少識別碼或 OpenAlex 查無資料的論文（{names}）。")
add("ls_sb_summary", "{total} kết quả · {overlap} bài cốt lõi · {saved} bài đã có", "{total} results · {overlap} core papers · {saved} already saved", "{total} 筆結果 · {overlap} 篇核心文獻 · {saved} 篇已在文獻庫")
add("ls_sb_overlap_only", "Chỉ bài cốt lõi (≥2 hạt giống)", "Core papers only (≥2 seeds)", "僅顯示核心文獻（≥2 篇種子）")
add("ls_sb_hide_saved", "Ẩn bài đã có", "Hide already saved", "隱藏已儲存論文")
add("ls_sb_citations", "Trích dẫn", "Citations", "引用次數")
add("ls_sb_new", "Mới", "New", "新論文")
add("ls_sb_saved", "Đã có trong Thư viện", "Already in Library", "已在文獻庫中")
add("ls_sb_kept", "Đã giữ {count} bài vào dự án.", "Saved {count} papers to the project.", "已保留 {count} 篇論文至專案。")
add("ls_scope", "Phạm vi", "Scope", "範圍")
add("ls_all_papers", "Tất cả bài", "All papers", "全部論文")
add("ls_scope_inbox", "Chờ phân loại · {count}", "Unsorted · {count}", "待分類 · {count}")
add("ls_project_count_label", "{name} · {count}", "{name} · {count}", "{name} · {count}")
add("ls_open_folder", "Mở thư mục", "Open folder", "開啟資料夾")
add("ls_delete_project", "Xóa dự án", "Delete project", "刪除專案")
add("ls_delete_project_help", "Các bài sẽ chuyển về mục Chưa xếp dự án. File PDF vẫn được giữ.", "Papers will move back to Unsorted. PDF files are kept.", "論文將移回「未分類」，PDF 檔案會完整保留。")
add("ls_confirm_delete", "Xác nhận xóa", "Confirm delete", "確認刪除")
add("ls_project_deleted", "Đã xóa dự án và chuyển bài về mục Chưa xếp dự án.", "Project deleted and papers moved to Unsorted.", "已刪除專案，論文已移回「未分類」。")
add("ls_search", "Tìm nhanh", "Quick search", "快速搜尋")
add("ls_search_hint", "Tên bài, tác giả, tạp chí, DOI", "Title, author, journal, DOI", "篇名、作者、期刊、DOI")
add("ls_pdf", "Trạng thái PDF", "PDF status", "PDF 狀態")
add("ls_read", "Trạng thái đọc", "Reading status", "閱讀狀態")
add("ls_source", "Nguồn", "Source", "來源")
add("ls_order", "Sắp xếp", "Sort", "排序")
add("ls_rank", "Hạng SJR", "SJR quartile", "SJR 分區")
add("ls_rank_option", "Hạng: {value}", "Rank: {value}", "分區：{value}")
add("ls_q34", "Q3–Q4", "Q3–Q4", "Q3–Q4")
add("ls_unranked", "Chưa xếp hạng", "Unranked", "未分級")
add("ls_sjr", "Hạng SJR (Q1 → Q4)", "SJR rank (Q1 → Q4)", "SJR 分區（Q1 → Q4）")
add("ls_star_heading", "⭐ Chính", "⭐ Key", "⭐ 關鍵")
add("ls_author_et_al", "{author} et al.", "{author} et al.", "{author} et al.")
add("ls_read_ready_help", "Cần gắn ⭐ bài chính và có file PDF để mở trong Đọc bài chính",
    "Star a key paper and attach its PDF to open it in Key Paper Reader",
    "請將論文標為 ⭐ 核心並附加 PDF，即可在精讀關鍵論文開啟")
add("ls_no_projects", "Chưa có dự án. Tạo dự án đầu tiên để sắp xếp tài liệu.",
    "No projects yet. Create your first project to organize papers.",
    "尚無專案。建立第一個專案以整理文獻。")
add("ls_pdf_option", "PDF: {value}", "PDF: {value}", "PDF：{value}")
add("ls_read_option", "Đọc: {value}", "Read: {value}", "閱讀：{value}")
add("ls_source_option", "Nguồn: {value}", "Source: {value}", "來源：{value}")
add("ls_order_option", "Sắp xếp: {value}", "Sort: {value}", "排序：{value}")
add("ls_all", "Tất cả", "All", "全部")
add("ls_has_pdf", "Đã có PDF", "Has PDF", "已有 PDF")
add("ls_missing_pdf", "Chưa có PDF", "No PDF", "尚無 PDF")
add("ls_unread", "Chưa đọc", "Unread", "未讀")
add("ls_reading", "Đang đọc", "Reading", "閱讀中")
add("ls_scout", "B1: Tìm & chọn bài", "Step 1: Scout & Shortlist", "步驟 1：搜尋與篩選")
add("ls_snowball", "Mở rộng trích dẫn", "Citation expansion", "引文拓展")
add("ls_manual", "Tải lên", "Uploaded", "手動上傳")
add("ls_newest", "Mới lưu nhất", "Recently saved", "最近儲存")
add("ls_Q1", "Q1", "Q1", "Q1")
add("ls_Q2", "Q2", "Q2", "Q2")
add("ls_year", "Năm mới nhất", "Newest year", "最新年份")
add("ls_citations", "Trích dẫn cao nhất", "Most cited", "最高引用")
add("ls_select_all", "Chọn tất cả", "Select all", "全選")
add("ls_clear_selection", "Bỏ chọn", "Clear selection", "取消選取")
add("ls_destination", "Chọn dự án đích", "Choose destination project", "選擇目標專案")
add("ls_selected_count", "Đã chọn {count}", "{count} selected", "已選取 {count} 篇")
add("ls_assign", "Gán vào dự án", "Assign to project", "歸入專案")
add("ls_sb_transfer", "Mở rộng trích dẫn ({count})", "Expand citations ({count})", "引文拓展（{count}）")
add("ls_sb_seed_limit", "Tối đa 5 bài hạt giống.", "Up to 5 seed papers.", "最多選擇 5 篇種子文獻。")
add("ls_assigned", "Đã gán {count} bài vào dự án.", "Assigned {count} papers to the project.", "已將 {count} 篇論文歸入專案。")
add("ls_open_pdf", "Mở PDF", "Open PDF", "開啟 PDF")
add("ls_upload_pdf", "Tải PDF", "Upload PDF", "上傳 PDF")
add("ls_pdf_disappeared", "File PDF bị thiếu.", "PDF file is missing.", "找不到 PDF 檔案。")
add("ls_pdf_needs_project", "Hãy gán bài vào một dự án trước khi tải PDF.", "Assign this paper to a project before uploading a PDF.", "請先將論文歸入專案，再上傳 PDF。")
add("ls_save_pdf", "Lưu PDF", "Save PDF", "儲存 PDF")
add("ls_pdf_saved", "Đã lưu PDF: {filename}", "Saved PDF: {filename}", "已儲存 PDF：{filename}")
add("ls_pick_paper", "Chọn {title}", "Select {title}", "選取 {title}")
add("ls_delete_paper", "Xóa bài", "Delete paper", "刪除論文")
add("ls_delete_paper_help", "File PDF của bài (nếu có) sẽ được chuyển vào _Trash.", "The paper's PDF (if any) will be moved to _Trash.", "論文的 PDF（如有）將會移至 _Trash 資料夾。")
add("ls_paper_deleted", "Đã xóa bài.", "Paper deleted.", "已刪除論文。")
add("ls_paper", "Bài báo", "Paper", "論文")
add("ls_empty", "Không có bài nào trong phạm vi và bộ lọc đang chọn.", "No papers match the selected scope and filters.", "目前的範圍與篩選條件下沒有符合的論文。")
add("ls_read_status", "Đã đọc", "Read", "已讀")
add("ls_paper_year", "Năm", "Year", "年份")
add("ls_error_project_name_required", "Hãy nhập tên dự án.", "Please enter a project name.", "請輸入專案名稱。")
add("ls_error_project_name_exists", "Đã có dự án tên {detail}.", "A project named \"{detail}\" already exists.", "已有名稱為 {detail} 的專案。")
add("ls_error_project_not_found", "Không tìm thấy dự án ({detail}).", "Project not found ({detail}).", "找不到專案（{detail}）。")
add("ls_error_paper_not_found", "Không tìm thấy bài ({detail}).", "Paper not found ({detail}).", "找不到論文（{detail}）。")
add("ls_error_duplicate_paper", "Bài bị trùng với: {detail}", "Duplicate of paper: {detail}", "與既有論文重複：{detail}")
add("ls_error_duplicate_pdf", "PDF trùng mã SHA-256 với bài: {detail}", "PDF has the same SHA-256 hash as: {detail}", "PDF 的 SHA-256 雜湊值與此論文相同：{detail}")
add("ls_error_invalid_pdf", "Tệp đã chọn không phải PDF hợp lệ.", "Selected file is not a valid PDF.", "選取的檔案不是有效的 PDF。")
add("ls_error_paper_requires_project", "Hãy gán bài vào một dự án trước khi tải PDF.", "Assign the paper to a project before uploading a PDF.", "請先將論文歸入專案，再上傳 PDF。")
add("ls_error_paper_already_has_pdf", "Bài đã có PDF: {detail}", "Paper already has a PDF: {detail}", "此論文已附加 PDF：{detail}")
add("ls_error_invalid_managed_path", "Đường dẫn nằm ngoài thư mục quản lý: {detail}", "Path is outside the managed folder: {detail}", "路徑超出管理資料夾範圍：{detail}")
add("ls_error_local_path_not_found", "Không tìm thấy tệp hoặc thư mục: {detail}", "File or folder not found: {detail}", "找不到檔案或資料夾：{detail}")
add("ls_error_pdf_not_found", "Không tìm thấy PDF: {detail}", "PDF not found: {detail}", "找不到 PDF：{detail}")
add("ls_error_local_open_unavailable", "Tính năng mở tệp cục bộ cần Windows.", "Opening local files requires Windows.", "開啟本機檔案僅支援 Windows。")
add("ls_error_invalid_read_status", "Trạng thái đọc không hợp lệ: {detail}", "Invalid reading status: {detail}", "閱讀狀態無效：{detail}")
add("ls_error_operation", "Không thể hoàn tất thao tác. Kiểm tra quyền truy cập và thử lại.", "Could not complete the operation. Check permissions and try again.", "無法完成操作，請檢查存取權限後重試。")

# Library citation map
add("ls_map_toggle", "Bản đồ tương đồng ({count} nút)", "Similarity map ({count} nodes)", "相似度地圖（{count} 個節點）")
add("ls_map_waiting", "Tìm trích dẫn để xem kết quả và bản đồ.", "Find citations to view results and the map.", "搜尋引文以檢視結果與相似度地圖。")
add("ls_map_no_edges", "Chưa có đủ liên kết để vẽ Bản đồ tương đồng.", "Not enough links to draw the similarity map yet.", "連結數量不足，暫時無法繪製相似度地圖。")
add("ls_map_seed", "Bài hạt giống", "Seed papers", "種子文獻")
add("ls_map_overlap", "Bài cốt lõi (≥2 hạt giống)", "Core papers (≥2 seeds)", "核心文獻（≥2 篇種子）")
add("ls_map_related", "Bài gợi ý", "Suggested papers", "推薦文獻")
add("ls_map_alt", "Bản đồ tương đồng chủ đề của {count} bài", "Topic similarity map of {count} papers", "{count} 篇論文的主題相似度地圖")
add("ls_map_stats", "Năm {year} · Trích dẫn {citations}", "Year {year} · Citations {citations}", "年份 {year} · 引用次數 {citations}")
add("ls_map_overlap_ratio", "Nối {count}/{seeds} hạt giống", "Links {count}/{seeds} seeds", "連結 {count}/{seeds} 篇種子")
add("ls_map_seed_names", "Bài hạt giống liên kết · {names}", "Linked seed papers · {names}", "連結的種子文獻 · {names}")

# FB-129: Library project dashboard, detail dialog, and Reader handoff.
add("ls_project_actions", "Thao tác", "Actions", "操作")
add("ls_inbox_banner", "**{count} bài chưa xếp dự án**, gồm {scout_count} bài từ Bước 1: Tìm & chọn bài.", "**{count} unsorted papers** have not been assigned to a project yet, including {scout_count} from Step 1: Scout & Shortlist.", "**{count} 篇未分類論文**尚未歸入專案，其中 {scout_count} 篇來自步驟 1：搜尋與篩選。")
add("ls_classify_now", "Phân loại ngay", "Organize now", "立即分類")
add("ls_project_stats", "PDF: {pdf_count}/{total_papers} · ⭐ Bài chính: {key_paper_count} · Đã đọc: {read_count}", "PDF: {pdf_count}/{total_papers} · ⭐ Key papers: {key_paper_count} · Read: {read_count}", "PDF：{pdf_count}/{total_papers} · ⭐ 關鍵論文：{key_paper_count} · 已讀：{read_count}")
add("ls_open_project", "Mở dự án →", "Open project →", "開啟專案 →")
add("ls_back_projects", "← Tất cả dự án", "← All projects", "← 所有專案")
add("ls_key_only", "⭐ Chỉ bài chính", "⭐ Key only", "⭐ 僅關鍵論文")
add("ls_detail_title", "Chi tiết bài", "Paper details", "論文詳情")
add("ls_details", "Chi tiết", "Details", "詳情")
add("ls_move_to_project", "Xếp vào dự án", "Assign to project", "移入專案")
add("ls_more_filters", "Bộ lọc thêm", "More filters", "更多篩選")
add("ls_more_filters_active", "Bộ lọc thêm ({n})", "More filters ({n})", "更多篩選（{n}）")
add("ls_clear_more_filters", "Bỏ lọc", "Clear filters", "清除篩選")
add("ls_add_papers", "Thêm bài", "Add papers", "新增論文")
add("ls_add_upload_pdf", "Tải file PDF từ máy", "Upload PDF from computer", "從本機上傳 PDF")
add("ls_upload_needs_paper", "Xếp bài vào dự án trước khi tải PDF.", "Assign a paper to a project before uploading a PDF.", "請先將論文移入專案，再上傳 PDF。")
add("ls_get_pdf_note", "Lấy PDF / Ghi chú", "Get PDF / Notes", "取得 PDF／筆記")
add("ls_classify_note", "Phân loại & Ghi chú vào Dự án", "Project assignment & notes", "專案歸類與筆記")
add("ls_project_note", "Ghi chú ngắn cho dự án", "Short project note", "專案簡短筆記")
add("ls_save_note", "Lưu ghi chú", "Save note", "儲存筆記")
add("ls_paper_updated", "Đã cập nhật bài.", "Paper updated.", "已更新論文資訊。")
add("ls_pdf_management", "Lấy / Quản lý PDF", "Get / Manage PDF", "取得／管理 PDF")
add("ls_open_local_pdf", "Mở file PDF cục bộ", "Open local PDF", "開啟本機 PDF")
add("ls_replace_pdf", "Thả file PDF thay thế vào đây", "Drop a replacement PDF here", "將替換用 PDF 拖放至此")
add("ls_read_screen3", "Đọc bài chính →", "Read key papers →", "精讀關鍵論文 →")
add("ls_read_screen3_now", "Đọc bài chính ngay →", "Read in Key Paper Reader →", "立即前往精讀 →")
add("ls_read_ready", "Đọc {count} bài sẵn sàng →", "Read {count} ready papers →", "閱讀 {count} 篇已備妥論文 →")
add("ls_snowball_fallback", "Không tải được bài này? Mở rộng trích dẫn để tìm bài thay thế →", "Can't get this PDF? Expand citations to find alternatives →", "無法下載此論文？透過引文拓展尋找替代文獻 →")

add("ls_sb_project", "Chọn dự án", "Select project", "選擇專案")
add("ls_sb_oa_only", "Có PDF miễn phí", "Free PDF available", "有免費 PDF")
add("ls_sb_recent_only", "Bài mới (3 năm)", "Recent (3 years)", "近 3 年")
add("ls_sb_oa_badge", "Có PDF miễn phí", "Free PDF available", "有免費 PDF")
add("ls_sb_oa_unavailable", "Chưa tìm thấy PDF miễn phí", "No free PDF found", "未找到免費 PDF")
add("ls_sb_links", "Liên kết", "Links", "連結")
add("ls_sb_year_short", "Năm", "Year", "年份")
add("ls_sb_year", "Năm xuất bản", "Publication year", "出版年份")
add("ls_sb_title", "Tên bài", "Title", "篇名")
add("ls_sb_journal", "Tạp chí", "Journal", "期刊")
add("ls_sb_rank_cites", "Hạng / Trích dẫn", "Tier / Citations", "等級／引用次數")
add("ls_sb_link_short", "Nối {count}/{seeds}", "Links {count}/{seeds}", "連結 {count}/{seeds}")
add("ls_sb_save", "Lưu vào dự án", "Save to project", "儲存至專案")
add("ls_sb_unkeep", "Bỏ lưu", "Undo save", "取消儲存")
add("ls_sb_discarded", "Đã bỏ trong phiên", "Discarded in this session", "已於本次工作階段排除")
add("ls_sb_original_abstract", "Tóm tắt gốc", "Original abstract", "原始摘要")
add("ls_sb_no_abstract", "OpenAlex chưa có tóm tắt cho bài này.", "OpenAlex has no abstract for this paper.", "OpenAlex 尚無此論文的摘要。")
add("ls_sb_doi", "DOI", "DOI", "DOI")
add("ls_sb_open_access", "Mở PDF miễn phí", "Open free PDF", "開啟免費 PDF")
add("ls_sb_help_oa", "**PDF bị khóa?** Bật **Có PDF miễn phí** để tìm bài thay thế có thể đọc ngay.", "**PDF locked?** Turn on **Free PDF available** to find alternative papers you can read right away.", "**PDF 無法下載？** 開啟**有免費 PDF**，尋找可立即閱讀的替代文獻。")
add("ls_sb_help_core", "**Tìm bài kinh điển.** Chọn 2–5 bài hạt giống rồi xem bài cốt lõi nối nhiều hạt giống.", "**Find seminal papers.** Choose 2–5 seed papers and review core papers linked to multiple seeds.", "**尋找經典文獻。** 選取 2–5 篇種子文獻，檢視同時連結多篇種子的核心文獻。")
add("ls_sb_help_formula",
    "**Cách tính điểm. Chạy miễn phí trên máy này (không dùng AI).** Có tóm tắt: 45% văn bản (tiêu đề + tóm tắt), 35% chủ đề (OpenAlex Topics/Concepts), 20% liên kết hạt giống. Thiếu tóm tắt: 25% tiêu đề, 55% chủ đề, 20% liên kết. Nếu cả hai phía đều thiếu chủ đề, chia tỷ lệ phần đó cho văn bản và liên kết.",
    "**How scores are calculated. Runs free on this computer (no AI).** With abstract: 45% text (title + abstract), 35% topics (OpenAlex Topics/Concepts), 20% seed links. Without abstract: 25% title, 55% topics, 20% links. If both sides lack topics, that weight is redistributed proportionally to text and links.",
    "**計分方式（本機免費運算，不使用 AI）。** 有摘要：45% 文字（篇名＋摘要）、35% 主題（OpenAlex Topics/Concepts）、20% 種子連結。缺少摘要：25% 篇名、55% 主題、20% 連結。若雙方皆缺主題，則依比例重新分配至文字與連結。")
add("ls_sb_help_zones",
    "**Ba vòng.** ≥60% rất gần chủ đề · 35%–59% liên quan · <35% mở rộng.",
    "**Three rings.** ≥60% very similar · 35%–59% related · <35% broader.",
    "**三個環帶。** ≥60% 高度相似 · 35%–59% 相關 · <35% 延伸。")
add("ls_sb_help_map",
    "**Cách đọc bản đồ.** Hiện tối đa 30 bài có điểm cao nhất. Với 2–5 hạt giống, mỗi cung có tên hạt giống ở viền. Chấm vàng cam nối ít nhất 2 hạt giống. Điểm càng cao, chấm càng gần tâm. Chọn chấm để xem đường nối.",
    "**How to read the map.** Shows up to 30 top-scoring papers. With 2–5 seeds, each sector shows its seed name on the rim. Amber dots link to at least 2 seeds. Higher scores sit closer to the center. Click a dot to view its links.",
    "**如何閱讀地圖。** 顯示得分最高的最多 30 篇論文。選取 2–5 篇種子時，各扇區外緣會標示種子名稱。橙黃色節點連結至少 2 篇種子；分數越高越靠近中心。點擊節點即可檢視連線。")

add("ls_sb_help", "(?)", "(?)", "(?)")
add("ls_sb_help_seed", "**Bài hạt giống.** Chọn 1–5 bài để tìm tài liệu tham khảo và bài trích dẫn chúng.", "**Seed papers.** Select 1–5 papers to find their references and citing papers.", "**種子文獻。** 選取 1–5 篇論文，以探索其參考文獻與引用它們的後續研究。")
add("ls_map_ring_0", "Rất gần chủ đề", "Very similar", "高度相似")
add("ls_map_ring_1", "Liên quan", "Related", "相關")
add("ls_map_ring_2", "Mở rộng", "Broader", "延伸")
add("ls_map_hint", "Đang hiển thị Top {shown} / {total} kết quả · Bấm chấm để xem chi tiết",
    "Showing top {shown} / {total} results · Click a dot for details",
    "顯示前 {shown} / {total} 筆結果 · 點擊節點檢視詳情")
add("ls_map_center", "Tâm chủ đề", "Topic center", "主題中心")
add("ls_map_zone", "Vùng", "Ring", "環帶")
add("ls_map_zone_counts", "{close} Rất gần · {related} Liên quan · {broad} Mở rộng",
    "{close} Very similar · {related} Related · {broad} Broader",
    "{close} 高度相似 · {related} 相關 · {broad} 延伸")
add("ls_map_top_papers", "Bài sát chủ đề nhất", "Most similar papers", "最貼近主題的論文")
add("ls_map_breakdown", "Văn bản {text}% · Chủ đề {topic}% · Liên kết {link}% · Nối {count}/{seeds} hạt giống: {names}",
    "Text {text}% · Topics {topic}% · Links {link}% · Links {count}/{seeds} seeds: {names}",
    "文字 {text}% · 主題 {topic}% · 連結 {link}% · 連結 {count}/{seeds} 篇種子：{names}")
add("ls_map_fallback", "Đã điều chỉnh trọng số vì bài thiếu tóm tắt.",
    "Weights were adjusted because this paper has no abstract.",
    "此論文缺少摘要，系統已自動調整權重。")
add("ls_sb_topic", "Tương đồng chủ đề", "Topic similarity", "主題相似度")
add("ls_sb_similarity", "Tương đồng {pct}", "{pct} similar", "相似度 {pct}")
add("ls_sb_author_year", "Tác giả · Năm", "Author · Year", "作者 · 年份")
add("ls_sb_details", "Xem chi tiết", "View details", "檢視詳情")
add("ls_sb_close_card", "✕", "✕", "✕")
add("ls_sb_sort", "Sắp xếp", "Sort", "排序")
add("ls_sb_sort_relevance", "Sắp xếp: Liên quan nhất", "Sort: Most relevant", "排序：最相關")
add("ls_sb_sort_citations", "Sắp xếp: Trích dẫn cao nhất", "Sort: Most cited", "排序：最高引用")
add("ls_sb_sort_year", "Sắp xếp: Năm mới nhất", "Sort: Newest year", "排序：最新年份")
add("ls_sb_actions", "Thao tác", "Actions", "操作")
add("ls_sb_save_short", "Lưu", "Save", "儲存")
add("ls_sb_saved_short", "✓ Đã lưu", "✓ Saved", "✓ 已儲存")
add("ls_sb_restore", "Hoàn tác", "Undo", "復原")
add("ls_sb_prev", "‹ Trước", "‹ Prev", "‹ 上一頁")
add("ls_sb_next", "Sau ›", "Next ›", "下一頁 ›")
add("ls_sb_page_count", "Hiển thị {first}–{last} / {total} bài", "Showing {first}–{last} / {total} papers", "顯示第 {first}–{last} / 共 {total} 篇")
add("ls_sb_page_number", "Trang {page} / {pages}", "Page {page} / {pages}", "第 {page} / {pages} 頁")
add("ls_sb_discarded_short", "× Đã bỏ", "× Discarded", "× 已排除")

# ---------------------------------------------------------------- Package C1: Screen 3 Project Reader & Matrix Tables
add("rm_project_picker", "Dự án", "Project", "專案")
add("rm_tab_switcher", "Chế độ đọc", "Reading mode", "檢視模式")
add("rm_tab_read", "Đọc bài", "Read", "閱讀")
add("rm_tab_matrix", "Bảng ghi chú ({n})", "Note tables ({n})", "筆記表 ({n})")
add("rm_help_short",
    "**3. Đọc bài chính (theo Dự án)**\n\n- Chỉ hiển thị các bài trong dự án **đã có file PDF cục bộ** (bài gắn `⭐` đứng đầu).\n- **Đọc bài**: Đọc thủ công với trình xem PDF cục bộ, đồng bộ trạng thái đọc & `⭐ Bài chính` với Thư viện. Chạy miễn phí trên máy này (không dùng AI).\n- **Bảng ghi chú**: Tạo nhiều bảng ma trận `4 + n` cột (tối đa 20 cột = 4 cố định + 16 tùy biến), sửa trực tiếp và xuất CSV / Excel.",
    "**3. Key Paper Reader (by Project)**\n\n- Displays only papers in the project **with a local PDF file** (`⭐` key papers listed first).\n- **Read paper**: Manual reading in the local PDF viewer, synced with Library for reading status & `⭐ Key paper`. Runs free locally (no AI).\n- **Note table**: Create multiple `4 + n` matrix tables (up to 20 columns = 4 fixed + 16 custom), edit inline, and export CSV / Excel.",
    "**3. 精讀關鍵論文（依專案）**\n\n- 僅顯示專案中**已有本機 PDF 檔案**的論文（`⭐` 關鍵論文排在最前）。\n- **閱讀論文**：使用本機 PDF 閱讀器手動精讀，與文獻庫雙向同步閱讀狀態與 `⭐ 關鍵論文`；全程本機免費執行（不使用 AI）。\n- **筆記表**：建立多張 `4 + n` 矩陣表（最多 20 欄 = 4 固定欄 + 16 自訂欄），直接線上編輯並匯出 CSV / Excel。")
add("rm_no_projects_title", "Chưa có dự án nào", "No projects yet", "尚無專案")
add("rm_no_projects_body",
    "Hãy tạo dự án và gắn file PDF cho bài báo ở Thư viện trước khi đọc và lập bảng ghi chú.",
    "Create a project and attach PDF files to papers in Library before reading and building note tables.",
    "請先在文獻庫建立專案並為論文附加 PDF，再開始精讀與建立筆記表。")
add("rm_no_pdf_title", "Dự án chưa có PDF", "No PDFs in this project", "此專案尚無 PDF")
add("rm_no_pdf_body",
    "Dự án này chưa có bài báo nào kèm file PDF. Hãy tải hoặc thêm PDF ở Thư viện.",
    "This project has no papers with an attached PDF yet. Download or attach PDFs in Library.",
    "此專案尚無附帶 PDF 檔案的論文。請前往「文獻庫」下載或新增 PDF。")
add("rm_go_library", "Mở Thư viện →", "Open Library →", "開啟文獻庫 →")

# Fixed 4 columns + custom column presets
add("rm_fixed_1", "1. STT", "1. No.", "1. 序號")
add("rm_fixed_2", "2. Tên bài", "2. Paper title", "2. 篇名")
add("rm_fixed_3", "3. Tác giả & Năm", "3. Author & Year", "3. 作者與年份")
add("rm_fixed_4", "4. Tạp chí", "4. Journal", "4. 期刊")
add("rm_fixed_badges_label", "4 cột cố định (tự động điền, khóa sửa):", "4 fixed columns (auto-filled, read-only):", "4 個固定欄（自動填入、鎖定編輯）：")

add("rm_tpl_tccm", "TCCM chuẩn (4+6)", "Standard TCCM (4+6)", "標準 TCCM (4+6)")
add("rm_tpl_quant", "Định lượng & Giả thuyết (4+7)", "Quantitative & Hypotheses (4+7)", "量化與假設 (4+7)")
add("rm_tpl_custom", "Tự tạo từ đầu (4+n)", "Custom from scratch (4+n)", "從頭自訂 (4+n)")
add("rm_quick_tccm", "TCCM chuẩn 4+6", "Standard TCCM 4+6", "標準 TCCM 4+6")
add("rm_quick_quant", "Định lượng 4+7", "Quantitative 4+7", "量化與假設 4+7")
add("rm_quick_custom", "✏️ Tự thiết kế 4+n", "✏️ Custom design 4+n", "✏️ 自訂設計 4+n")

add("rm_preset_theory", "Lý thuyết", "Theory", "理論基礎")
add("rm_preset_context", "Bối cảnh", "Context", "研究情境")
add("rm_preset_characteristics", "Đặc điểm / Biến", "Characteristics / Variables", "特徵／變數")
add("rm_preset_method", "Phương pháp", "Method", "研究方法")
add("rm_preset_findings", "Phát hiện chính", "Key findings", "主要發現")
add("rm_preset_limitations", "Hạn chế & Hướng NC", "Limitations & Future research", "限制與未來方向")
add("rm_preset_hypotheses", "Giả thuyết", "Hypotheses", "研究假設")
add("rm_preset_iv", "Biến độc lập (IV)", "Independent variables (IV)", "自變數 (IV)")
add("rm_preset_med_mod", "Biến trung gian / Điều tiết", "Mediators / Moderators", "中介／調節變數")
add("rm_preset_dv", "Biến phụ thuộc (DV)", "Dependent variables (DV)", "依變數 (DV)")
add("rm_preset_sample_data", "Mẫu & Dữ liệu", "Sample & Data", "樣本與資料")
add("rm_preset_analysis_method", "Phương pháp phân tích", "Analysis method", "分析方法")
add("rm_custom_col_default", "Cột tùy biến {k}", "Custom column {k}", "自訂欄位 {k}")

# Matrix management bar & builder dialog/expander
add("rm_default_table_name", "Bảng {k}: Ma trận của {project}", "Table {k}: Matrix of {project}", "表 {k}：{project} 矩陣")
add("rm_table_option", "{name} (4+{n})", "{name} (4+{n})", "{name} (4+{n})")
add("rm_pick_table", "Chọn bảng ghi chú", "Select note table", "選擇筆記表")
add("rm_no_table_option", "Chưa có bảng tổng hợp", "No synthesis table yet", "尚無綜合矩陣表")
add("rm_btn_new_table", "+ Tạo bảng mới", "+ New table", "+ 新增表格")
add("rm_btn_edit_cols", "Sửa cột", "Edit columns", "編輯欄位")
add("rm_btn_delete_table", "Xóa bảng", "Delete table", "刪除表格")
add("rm_confirm_delete_prompt", "Xóa vĩnh viễn bảng \"{name}\" và dữ liệu các ô?", "Permanently delete table \"{name}\" and all its cell data?", "確定永久刪除「{name}」及其所有儲存格資料嗎？")
add("rm_btn_confirm_delete", "Xác nhận xóa", "Confirm delete", "確認刪除")
add("rm_btn_cancel", "Hủy", "Cancel", "取消")
add("rm_btn_export_csv", "Xuất CSV", "Export CSV", "匯出 CSV")
add("rm_btn_export_xlsx", "Xuất Excel (.xlsx)", "Export Excel (.xlsx)", "匯出 Excel (.xlsx)")
add("rm_starred_only", "⭐ Chỉ hiện bài chính", "⭐ Key papers only", "⭐ 僅顯示關鍵論文")
add("rm_starred_empty", "Chưa có bài nào được gắn ⭐ Bài chính trong dự án này.", "No papers are marked as ⭐ Key paper in this project yet.", "此專案尚未標記任何 ⭐ 關鍵論文。")

add("rm_empty_tables_title", "Dự án chưa có bảng ghi chú nào", "This project has no note tables yet", "此專案尚無筆記表")
add("rm_empty_tables_body",
    "Chọn nhanh một mẫu cột bên dưới để tạo bảng `4 + n` đầu tiên, hoặc tự thiết kế bộ cột riêng cho đề tài của bạn.",
    "Pick a column template below to create your first `4 + n` table, or design your own columns for your topic.",
    "從下方快速選擇欄位範本建立第一張 `4 + n` 表格，或針對您的研究主題自訂欄位。")

add("rm_form_create_title", "Tạo bảng ghi chú mới", "Create new note table", "建立新筆記表")
add("rm_form_edit_title", "Sửa cấu trúc cột bảng ghi chú", "Edit note table columns", "編輯筆記表欄位結構")
add("rm_table_name_label", "Tên bảng", "Table name", "表格名稱")
add("rm_mode_label", "Chế độ khởi tạo cột", "Column setup mode", "欄位範本模式")
add("rm_col_count_label", "Số cột tùy biến n (1–16)", "Custom columns n (1–16)", "自訂欄位數 n (1–16)")
add("rm_col_count_note", "Tối đa 20 cột = 4 cố định + 16 tùy biến", "Max 20 columns = 4 fixed + 16 custom", "最多 20 欄 = 4 固定欄 + 16 自訂欄")
add("rm_col_order_hdr", "Thứ tự", "Order", "順序")
add("rm_col_color_hdr", "Màu", "Color", "顏色")
add("rm_col_name_label", "Tên cột {order}", "Column {order} name", "第 {order} 欄名稱")
add("rm_col_hint_label", "Ghi chú / hướng dẫn điền cột (tùy chọn)", "Column note / guide (optional)", "欄位填寫說明（選填）")
add("rm_col_hint_ph", "vd: Ghi rõ N, quốc gia, phương pháp phân tích", "e.g., Note N, country, analysis method", "例如：記錄樣本數 N、國家、分析方法")
add("rm_btn_save_table", "Lưu bảng", "Save table", "儲存表格")
add("rm_err_table_name", "Tên bảng không được để trống.", "Table name cannot be empty.", "表格名稱不可留空。")
add("rm_err_col_name", "Tên các cột tùy biến không được để trống (kiểm tra cột {order}).", "Custom column names cannot be empty (check column {order}).", "自訂欄位名稱不可留空（請檢查第 {order} 欄）。")
add("rm_toast_table_saved", "Đã lưu cấu trúc bảng ghi chú.", "Note table structure saved.", "已儲存筆記表結構。")
add("rm_toast_table_deleted", "Đã xóa bảng ghi chú.", "Note table deleted.", "已刪除筆記表。")
add("rm_btn_save_cells", "Lưu thay đổi", "Save changes", "儲存變更")
add("rm_toast_cells_saved", "Đã lưu {n} ô thay đổi vào bảng ghi chú.", "Saved {n} cell changes to note table.", "已將 {n} 個變更儲存格寫入筆記表。")
add("rm_toast_no_cell_changes", "Không có thay đổi mới cần lưu.", "No new changes to save.", "沒有需要儲存的新變更。")
add("rm_grid_alt", "Bảng tổng hợp ma trận tài liệu của dự án", "Project literature synthesis matrix table", "專案文獻綜合矩陣表")
add("rm_col_legend_caption", "Màu cột trên PDF:", "Column colors on PDF:", "PDF 上的欄位標記色：")

# Tab Read Paper (Package C1 frame, 0 automatic AI calls)
add("rm_read_status_unread", "Chưa đọc", "Unread", "未讀")
add("rm_read_status_skimmed", "Đang đọc", "Reading", "閱讀中")
add("rm_read_status_read", "Đã đọc", "Read", "已讀")
add("sc_save_none_help", "Giữ ít nhất một bài (mở tên bài, bấm Giữ) rồi mới lưu được.",
    "Keep at least one paper (open a paper title and click Keep) before saving.", "請先保留至少一篇論文（點擊篇名並按「保留」）再儲存。")
add("sc_busy_other", "Đang có một lượt tìm khác chạy ở trang \"{page}\". Đợi nó xong rồi hãy bắt đầu lượt mới.",
    "Another search is running on \"{page}\". Wait for it to finish before starting a new one.",
    "「{page}」頁面正有另一筆搜尋執行中，請等待完成後再開始新搜尋。")
add("sc_busy_open", "Mở lượt đang chạy", "Open running search", "開啟進行中的搜尋")
add("sc_fail_search", "Tìm bài không thành công: nguồn dữ liệu không trả lời hoặc bị lỗi. Những gì bạn đã nhập vẫn còn bên dưới.",
    "Search failed: the data source did not respond or returned an error. Your input is still saved below.",
    "搜尋失敗：資料來源無回應或發生錯誤。您輸入的內容仍保留在下方。")
add("sc_fail_details", "Chi tiết lỗi", "Error details", "錯誤詳情")
add("sc_fail_dismiss", "Đóng thông báo", "Dismiss", "關閉通知")
add("sc_field_change", "Sửa tiêu chí", "Edit criteria", "修改條件")
add("sc_field_banner", "Lượt quét đang chờ bạn xác nhận tiêu chí trước khi tìm bài.",
    "This scan is waiting for you to confirm the criteria before searching.", "此輪掃描正等待您確認條件後再開始搜尋。")
add("sc_field_open_btn", "Xác nhận tiêu chí", "Confirm criteria", "確認條件")
add("ph_choose", "Chọn…", "Select…", "請選擇…")
add("rm_more_menu", "Thông tin", "Paper info", "論文資訊")
add("rm_team_role_alvin", "Điều phối", "Coordinator", "協調")
add("rm_team_role_mimi", "Soi PDF", "PDF inspection", "檢查 PDF")
add("rm_team_role_bella", "Biên tập", "Editor", "編輯")
add("rm_team_role_leo", "Kiểm chứng", "Verifier", "查證")
add("rm_team_role_user", "Duyệt ô", "Cell review", "審核儲存格")
add("rm_team_node", "Node: {node}", "Node: {node}", "節點：{node}")
add("rm_team_column", "Cột {order}. {name}", "Column {order}. {name}", "第 {order} 欄：{name}")
add("rm_team_verified", "✓ Đã kiểm p.{page}", "✓ Verified on p.{page}", "✓ 已查證第 {page} 頁")
add("rm_team_unverified", "⚠ Cần đối chiếu PDF", "⚠ Check against the PDF", "⚠ 請核對 PDF")
add("rm_team_unverified_excerpt", "Đoạn trích chưa xác minh", "Unverified excerpt", "未驗證的摘錄")
add("rm_team_view_pdf", "Xem trên PDF · Trang {page}", "View in PDF · Page {page}", "查看 PDF · 第 {page} 頁")
add("rm_team_waiting", "Nhóm trợ lý · Đang chờ duyệt Cột {order}", "Assistant team · Column {order} awaiting review", "助理團隊 · 第 {order} 欄待審核")
add("rm_team_floating", "Nhóm trợ lý", "Assistant team", "助理團隊")
add("rm_team_reopen", "Mở lại", "Reopen", "重新開啟")
add("rm_team_draft", "Nội dung bản nháp", "Draft text", "草稿內容")
add("rm_team_approve", "Lưu vào cột {order}", "Save to column {order}", "儲存至第 {order} 欄")
add("rm_team_unverified_hint", "Bấm Xem trên PDF để đối chiếu trước khi lưu.",
    "Click View on PDF to check before saving.", "請點選「在 PDF 檢視」核對後再儲存。")
add("rm_team_skip", "Bỏ qua ô trống", "Skip empty cell", "略過空白儲存格")
add("rm_team_refine", "Nhập ghi chú để Bella sửa bản nháp", "Ask Bella to revise the draft", "輸入備註，請 Bella 修改草稿")
add("rm_team_no_key", "Thêm API key AI trong Cài đặt để dùng Nhóm trợ lý.", "Add an AI API key in Settings to use Assistant team.", "請在設定中新增 AI API 金鑰以使用助理團隊。")
add("rm_team_error", "Nhóm trợ lý gặp lỗi. Hãy thử lại.", "Assistant team encountered an error. Please retry.", "助理團隊發生錯誤，請再試一次。")
add("rm_team_retry", "Thử lại", "Retry", "重試")
add("rm_manual_cell_box_title", "Điền nhanh vào bảng đang chọn", "Quick fill into active table", "快速填入當前矩陣表")
add("rm_manual_no_table", "Dự án chưa có bảng tổng hợp. Chuyển sang tab **Bảng tổng hợp** để tạo bảng `4+n`.", "No synthesis table yet. Switch to **Synthesis tables** to create a `4+n` table.", "此專案尚無綜合矩陣表。請切換至**綜合矩陣表**分頁建立 `4+n` 表格。")
add("rm_notice_dismiss", "Ẩn thông báo này", "Hide this notice", "隱藏此訊息")
add("rm_manual_pick_col", "Cột cần điền", "Target column", "目標欄位")
add("rm_manual_cell_content", "Nội dung ô (lưu thủ công)", "Cell content (saved manually)", "儲存格內容（手動儲存）")
add("rm_manual_stamp_page", "Gắn kèm trang đang mở (p.{page})", "Attach current PDF page (p.{page})", "附上目前開啟頁碼 (p.{page})")
add("rm_manual_save_cell", "Lưu ô", "Save cell", "儲存此格")
add("rm_manual_append_cell", "Nối thêm dòng", "Append line", "換行追加")
add("rm_manual_cell_saved", "Đã lưu vào cột \"{col}\".", "Saved to column \"{col}\".", "已儲存至「{col}」欄。")

# ---------------------------------------------------------------- Package C2-Wire: 100%-width PDF Annotator & Thin Pill Bar
add("rm_c2_no_table_banner", "Chưa có bảng tổng hợp cho dự án này", "No synthesis table for this project yet", "此專案尚無綜合矩陣表")
add("rm_c2_create_table_now", "+ Tạo bảng ngay", "+ Create table now", "+ 立即建立表格")
add("rm_c2_pill_empty_hint", "Ô này chưa có dữ liệu cho bài hiện tại. Tô đoạn văn trên PDF để gán nhanh hoặc gõ trực tiếp bên dưới.", "This cell is empty for the current paper. Highlight text in the PDF to assign quickly, or type directly below.", "目前論文在此欄位尚無資料。在 PDF 上反白段落即可快速填入，或在下方直接輸入。")
add("rm_c2_pill_page_refs", "Trang tham chiếu: {refs}", "Page refs: {refs}", "參照頁碼：{refs}")
add("rm_c2_pill_page_hint", "Gõ (p.X) để ghi trang PDF.", "Type (p.X) to record the PDF page.", "輸入 (p.X) 以標註 PDF 頁碼。")
add("rm_c2_pill_save", "Lưu", "Save", "儲存")
add("rm_c2_pill_clear", "Xóa nội dung ô", "Clear cell", "清除內容")
add("rm_c2_pill_cleared", "Đã xóa nội dung ô \"{col}\".", "Cleared content in column \"{col}\".", "已清除「{col}」欄內容。")
add("rm_c2_toast_assigned", "Đã đưa vào Cột {k} · {col} (p.{page})", "Assigned to Column {k} · {col} (p.{page})", "已填入第 {k} 欄 · {col} (p.{page})")
add("rm_c2_toast_annot_deleted", "Đã xóa ghi chú trên PDF.", "Deleted PDF annotation.", "已刪除 PDF 標註。")
add("rm_c2_note_popover", "Ghi chú bài", "Paper note", "論文筆記")

# Localized labels passed into render_pdf_annotator (`VI / EN / 繁體中文`)
add("rm_pdf_prev_page", "Trang trước", "Previous page", "上一頁")
add("rm_pdf_next_page", "Trang sau", "Next page", "下一頁")
add("rm_pdf_page", "Trang", "Page", "頁碼")
add("rm_pdf_document", "Tài liệu PDF", "PDF document", "PDF 文件")
add("rm_pdf_column", "Cột gán", "Target column", "目標欄位")
add("rm_pdf_highlight", "Gán cột", "Assign column", "填入欄位")
add("rm_pdf_translate", "Dịch", "Translate", "翻譯")
add("rm_pdf_translations", "Bản dịch đã lưu trên trang", "Saved translations on this page", "本頁已儲存的翻譯")
add("rm_pdf_tr_note", "Bản dịch", "Translation", "翻譯")
add("rm_pdf_collapse", "Thu gọn", "Collapse", "收合")
add("rm_pdf_expand", "Mở rộng", "Expand", "展開")
add("rm_pdf_delete", "Xóa", "Delete", "刪除")
add("rm_pdf_loading", "Đang tải PDF…", "Loading PDF…", "正在載入 PDF…")
add("rm_pdf_load_error", "Không thể hiển thị file PDF.", "Could not display PDF file.", "無法顯示 PDF 檔案。")
add("rm_pdf_empty", "Không có PDF để hiển thị.", "No PDF to display.", "沒有可顯示的 PDF。")
add("rm_pdf_quote_missing", "Không tìm thấy đoạn trích trên trang này.", "Quote not found on this page.", "此頁找不到該段引文。")

# Speed Guard status and automatic Scout discovery.
add("sc_speed_primary", "Đang phân tích ý tưởng…", "Analyzing your idea…", "正在分析您的研究構想…")
add("sc_speed_backup_provider", "Đang chuyển model dự phòng…", "Switching to backup model…", "正在切換至備用模型…")
add("sc_speed_dynamic_discovery", "Đang chuẩn bị truy vấn dự phòng…", "Preparing fallback queries…", "正在準備備援查詢…")
add("chat_sc_query_ready", "MiMi sẽ tìm bài ngay bằng từ khóa bạn nhập.",
    "MiMi will search now using your keywords.", "MiMi 將立刻使用您輸入的關鍵字搜尋。")
add("ev_sc_query_ready", "Dùng ngay {n} truy vấn đã nhập.", "Using {n} supplied queries directly.", "直接使用 {n} 個輸入的查詢。")
add("chat_sc_dynamic_concepts", "Gợi ý dự phòng: {concepts}. Bạn duyệt trước khi MiMi tìm bài nhé.", "Fallback suggestions: {concepts}. Review them before MiMi searches.", "備援建議：{concepts}。請在 MiMi 搜尋前確認。")
add("ev_sc_dynamic_concepts", "Đã chuẩn bị {n} truy vấn dự phòng.", "Prepared {n} fallback queries.", "已準備 {n} 組備援查詢。")
add("chat_sc_dynamic_empty", "Bạn hãy nhập truy vấn học thuật để MiMi tìm bài.", "Please enter academic queries for MiMi to search papers.", "請輸入學術查詢詞，讓 MiMi 為您搜尋論文。")
add("rm_team_writing", "{name} đang viết…", "{name} is writing…", "{name} 正在撰寫…")
add("rm_team_speed_primary", "Đang soạn ô từ các trang MiMi chọn…",
    "Drafting the cell from MiMi’s pages…", "正在根據 MiMi 選出的頁面撰寫儲存格草稿…")
add("rm_team_speed_backup_provider", "Đang chuyển model dự phòng…",
    "Switching to a backup model…", "正在切換至備用模型…")
add("rm_team_speed_dynamic_discovery", "Đang trích đoạn liên quan từ PDF…",
    "Extracting a relevant passage from the PDF…", "正在從 PDF 擷取相關段落…")
add("chat_sc_hand_off_search", "Leo, tìm bài với {n} truy vấn này nhé.",
    "Leo, please search papers with these {n} queries.", "Leo，請用這 {n} 組查詢搜尋論文。")
add("trace_sc_hand_off_search", "Node: coordinator · route(state) → search_openalex (Python thuần)",
    "Node: coordinator · route(state) → search_openalex (plain Python)",
    "Node: coordinator · route(state) → search_openalex（純 Python）")

add("sc_confirm_query_help", "Tích gợi ý bên trái hoặc sửa và thêm ở ô bên phải (mỗi dòng một truy vấn, tối đa {max}).",
    "Tick suggestions on the left, or edit and add queries on the right (one per line, up to {max}).",
    "勾選左側建議，或在右側修改與新增查詢（每行一組，最多 {max} 組）。")
add("sc_kw_count_ready", "{n} / {max} truy vấn sẵn sàng", "{n} / {max} queries ready", "已就緒 {n} / {max} 組查詢")
add("sc_kw_more_acronyms", "Thêm chữ viết tắt", "More acronyms", "更多縮寫")
add("sc_query_placeholder", "Ví dụ: scholarship disbursement delay\ninternational student mental health",
    "e.g., scholarship disbursement delay\ninternational student mental health",
    "例如：scholarship disbursement delay\ninternational student mental health")
add("sc_acronym_meaning", "Nghĩa của {acronym}", "Meaning of {acronym}", "{acronym} 的全稱")
add("sc_edit_queries", "Sửa từ khóa & tìm lại", "Edit queries & search again", "修改查詢並重新搜尋")
add("sc_query_no_matches", "Không tìm thấy bài. Hãy thử mở rộng hoặc chuẩn hóa từ khóa.",
    "No papers found. Try broadening or standardizing your keywords.", "找不到符合的論文。請嘗試放寬或使用更標準的關鍵字。")

add("sc_hub_caption", "Bảng làm việc tìm và chọn bài", "Paper discovery workspace", "論文搜尋工作區")
add("sc_hub_back", "Bảng làm việc", "Workspace", "工作區")
add("sc_hub_idea", "Trò chuyện tìm ý tưởng", "Explore ideas via chat", "對話探索研究構想")
add("sc_hub_idea_short", "Tìm ý tưởng", "Idea search", "構想搜尋")
add("sc_hub_field", "Bài theo lĩnh vực", "Papers by field", "依領域搜尋")
add("sc_hub_field_search", "Tìm bài theo lĩnh vực", "Find papers by field", "依領域搜尋論文")
add("sc_hub_locked", "Chế độ miễn phí & kết nối", "Free mode & connections", "免費模式與連線")
add("sc_hub_idea_help", "Dùng khi bạn có ý tưởng và muốn chuyển nó thành truy vấn học thuật.",
    "Use when you have an idea and want to turn it into academic queries.", "適合已有初步構想，想轉換為學術查詢式時使用。")
add("sc_hub_field_help", "Quét bài mới hoặc bài có nhiều trích dẫn trong các lĩnh vực bạn chọn.",
    "Scan recent or highly cited papers in your selected fields.", "掃描所選領域的最新論文或高被引論文。")
add("sc_hub_history_help", "Mở lại các phiên tìm bài và xem kết quả đã lưu.",
    "Reopen searches and view their saved results.", "重新開啟搜尋並查看已儲存的結果。")
add("sc_hub_locked_help", "Xem ứng dụng chạy miễn phí trên máy ra sao và khóa API nào đang kết nối.",
    "See what runs free locally and which optional API keys are connected.", "檢視本機免費功能以及目前已連線的選用 API 金鑰。")
add("sc_hub_ai", "Có AI", "AI configured", "已設定 AI")
add("sc_hub_local", "Free-Local", "Free-Local", "Free-Local")
add("sc_hub_saved", "{n} phiên", "{n} sessions", "{n} 個工作階段")
add("sc_hub_connections", "{n}/4 nguồn đã cấu hình", "{n}/4 sources configured", "{n}/4 個來源已設定")

add("sc_field_fields", "Lĩnh vực", "Fields", "研究領域")
add("sc_field_journal", "Tên tạp chí (tùy chọn)", "Journal name (optional)", "期刊名稱（選填）")
add("sc_field_mode", "Chế độ quét", "Scan mode", "掃描模式")
add("sc_field_newest_top", "Mới nhất trên tạp chí Top", "Newest in top journals", "頂尖期刊最新論文")
add("sc_field_most_cited", "Trích dẫn cao nhất", "Most cited", "最高引用")
add("sc_field_rising", "Đang bùng nổ", "Rising fast", "快速竄升")
add("sc_field_keywords", "Từ khóa phụ (tùy chọn)", "Additional keywords (optional)", "附加關鍵字（選填）")
add("sc_field_quick", "Cấu hình nhanh", "Quick setup", "快速設定")
add("sc_field_review", "Duyệt tiêu chí", "Review criteria", "檢視條件")
add("sc_field_prompt", "Ví dụ: Tìm bài mới trên tạp chí Tier 1 về Hệ thống thông tin và Marketing",
    "e.g., Find recent papers in Tier 1 journals on Information Systems and Marketing",
    "例如：搜尋資訊系統與行銷領域 Tier 1 期刊的最新論文")
add("sc_field_citations", "Trích dẫn", "Citations", "引用次數")
add("sc_field_velocity", "Trích dẫn/năm", "Citations/year", "年均引用")
add("sc_field_estimated", "Ước lượng · Xếp hạng có thể dùng tín hiệu OpenAlex.",
    "Estimated · Ranking may use OpenAlex signals.", "估算 · 分級可能依據 OpenAlex 指標。")
add("sc_field_topics_label", "Chủ đề nổi bật · {topics}", "Trending topics · {topics}", "熱門主題 · {topics}")
add("chat_sc_field_planned", "Mình đã chuẩn bị tiêu chí. Bạn xem lại trước khi MiMi tìm bài nhé.",
    "The criteria are ready for your review before MiMi searches.", "搜尋條件已備妥，請在 MiMi 搜尋前確認。")
add("chat_sc_field_confirmed", "Đã xác nhận tiêu chí quét.", "Scan criteria confirmed.", "已確認搜尋條件。")
add("chat_sc_field_topics", "Các chủ đề nổi bật · {topics}", "Common topics · {topics}", "熱門主題 · {topics}")

add("sc_connection_heading", "Nguồn cấu hình", "Configured sources", "已設定來源")
add("sc_connection_ai", "AI LLM", "AI LLM", "AI LLM")
add("sc_connection_openalex", "OpenAlex", "OpenAlex", "OpenAlex")
add("sc_connection_tavily", "Tavily Web Search", "Tavily Web Search", "Tavily Web Search")
add("sc_connection_sjr", "Scimago SJR CSV", "SCImago SJR CSV", "SCImago SJR CSV")
add("sc_connection_ready", "Đã cấu hình", "Configured", "已設定")
add("sc_connection_ai_off", "Tạm khóa tính năng AI", "AI features paused", "AI 功能已暫停")
add("sc_connection_oa_key", "Dùng API key đã lưu", "Using saved API key", "使用已儲存的 API key")
add("sc_connection_oa_free", "Truy vấn miễn phí · dùng email để đăng ký API key",
    "Free queries · register an API key with your email", "免費查詢 · 可用電子郵件申請 API key")
add("sc_local_notice", "Chế độ dự phòng đang áp dụng cho {sources}.",
    "Fallback mode applies to {sources}.", "{sources} 使用備援模式。")
add("sc_fallback_heading", "Khi thiếu API key hoặc dịch vụ đổi chính sách",
    "When an API key is missing or service terms change", "缺少 API key 或服務條款變更時")
add("sc_fallback_intro", "Ưu tiên làm việc miễn phí và lưu dữ liệu cục bộ. Chỉ các thao tác cần dịch vụ ngoài mới phụ thuộc vào API key.",
    "Prioritizes free local workflows and local storage. Only features calling external services depend on an API key.",
    "優先提供免費本機流程與本機儲存，僅需連線外部服務的操作才依賴 API key。")
add("sc_fallback_without", "Khi thiếu cấu hình", "When unconfigured", "未設定時")
add("sc_fallback_option", "Phương án dự phòng", "Fallback option", "備援方案")
add("sc_fallback_without_ai",
    "Vẫn dùng bộ lọc lĩnh vực, SJR, Thư viện, mở rộng trích dẫn, bản đồ tương đồng, đọc PDF thủ công, ma trận 4+n và xuất CSV/XLSX.",
    "Field filters, SJR, Library, citation expansion, similarity map, manual PDF reading, 4+n matrix, and CSV/XLSX export still work.",
    "仍可使用領域篩選、SJR、文獻庫、引文拓展、相似度地圖、手動閱讀 PDF、4+n 矩陣與匯出 CSV/XLSX。")
add("sc_fallback_option_ai",
    "Phân tích ý tưởng phức tạp, Bella AI và dịch tóm tắt ở Bước 1 tạm khóa. Hướng dài hạn là endpoint OpenAI-compatible cục bộ (Ollama hoặc LM Studio).",
    "Complex idea analysis, Bella AI, and abstract translation in Step 1 are paused. Long-term option: a local OpenAI-compatible endpoint (Ollama or LM Studio).",
    "步驟 1 的進階構想分析、Bella AI 與摘要翻譯將暫停。長期方案為本機 OpenAI 相容端點（Ollama 或 LM Studio）。")
add("sc_fallback_without_openalex",
    "Vẫn gửi được truy vấn OpenAlex cơ bản miễn phí, trong giới hạn của dịch vụ.",
    "Basic free OpenAlex queries still work within service limits.", "在服務額度限制內仍可免費執行基本 OpenAlex 查詢。")
add("sc_fallback_option_openalex",
    "Nếu dịch vụ thay đổi, nhập PDF, DOI hoặc BibTeX vào Thư viện để tiếp tục đọc và tổng hợp.",
    "If the service changes, import PDF, DOI, or BibTeX into Library to continue reading and synthesis.",
    "若服務政策變更，可匯入 PDF、DOI 或 BibTeX 至文獻庫，繼續閱讀與整理。")
add("sc_fallback_without_tavily", "MiMi bỏ qua tối đa ba liên kết web ngoài lề.",
    "MiMi skips up to three supplementary web links.", "MiMi 會略過最多三個輔助網頁連結。")
add("sc_fallback_option_tavily", "Tìm bài học thuật vẫn chạy qua OpenAlex.",
    "Academic paper search still runs via OpenAlex.", "學術論文搜尋仍透過 OpenAlex 正常運作。")
add("sc_fallback_without_sjr", "Dùng dữ liệu xếp hạng dự phòng có sẵn.",
    "Uses built-in fallback ranking data.", "改用內建備援分級資料。")
add("sc_fallback_option_sjr", "Gắn nhãn Ước lượng khi dùng tín hiệu OpenAlex.",
    "Labels rankings as Estimated when using OpenAlex signals.", "使用 OpenAlex 指標時會標註為「估算」。")

add("ev_sc_field_planned", "Đã chuẩn bị tiêu chí quét.", "Scan criteria prepared.", "已備妥搜尋條件。")
add("ev_sc_field_confirmed", "Đã xác nhận tiêu chí quét.", "Scan criteria confirmed.", "已確認搜尋條件。")
add("ev_sc_field_topics", "Chủ đề nổi bật · {topics}", "Common topics · {topics}", "熱門主題 · {topics}")

add("sc_hub_ready", "AI + Dữ liệu chuẩn", "AI + Reference data", "AI＋標準資料")
add("sc_hub_partial", "AI · Dữ liệu dự phòng", "AI · Fallback data", "AI・備援資料")
add("sc_hub_limit_ai", "Cần khóa AI để phân tích sâu và tóm tắt lý do nghiên cứu",
    "No AI key: deep analysis and study rationale paused",
    "缺少 AI 金鑰，暫停深度分析與研究原因摘要")
add("sc_hub_limit_openalex", "Thiếu OpenAlex key, dùng hạn mức công khai",
    "No OpenAlex key: public limits apply", "缺少 OpenAlex 金鑰，使用公開存取配額")
add("sc_hub_limit_tavily", "Thiếu Tavily key, bỏ tra cứu web",
    "No Tavily key: web lookup skipped", "缺少 Tavily 金鑰，略過網頁查詢")
add("sc_hub_limit_sjr", "Thiếu SJR CSV, dùng hạng ước lượng",
    "No SJR CSV: journal ranks estimated", "缺少 SJR CSV，期刊等級可能採用估值")
add("sc_hub_card_limit", "Đang dùng chế độ dự phòng cho {sources}.",
    "Using fallback mode for {sources}.", "以下來源使用備援模式：{sources}。")
add("sc_hub_limit_link", "Xem chế độ miễn phí & kết nối →", "See free mode & connections →", "查看免費模式與連線狀態 →")
add("sc_hub_action_idea", "Bắt đầu trò chuyện →", "Start a conversation →", "開始對話 →")
add("sc_hub_action_field", "Mở quét lĩnh vực →", "Open field scan →", "開啟領域搜尋 →")
add("sc_hub_action_history", "Mở {n} phiên đã lưu →", "Open {n} saved sessions →", "開啟 {n} 個已儲存的工作階段 →")
add("sc_hub_action_locked", "Xem chi tiết & giải pháp →", "See details and workarounds →", "查看詳情與替代方式 →")
add("sc_f_all", "Tất cả", "All", "全部")
add("sc_f_journal", "Tạp chí", "Journal", "期刊")
add("sc_f_group", "Gom theo tạp chí", "Group by journal", "依期刊分組")
add("sc_f_flat", "Tắt để xem danh sách phẳng", "Turn off for a flat list", "關閉以檢視平面清單")
add("sc_f_classic", "Kinh điển (>300 trích dẫn)", "Seminal (>300 citations)", "經典（>300 次引用）")
add("sc_f_recent", "Mới (2 năm)", "Recent (2 years)", "近 2 年")
add("sc_f_journal_count", "{n} bài", "{n} papers", "{n} 篇")
add("sc_field_topics_heading", "Chủ đề nổi bật", "Trending topics", "熱門主題")
add("sc_field_no_topics", "Chưa có chủ đề", "No topics yet", "尚無主題")
add("chat_sc_field_start", "MiMi, bắt đầu quét {journals} tạp chí trong danh mục cho {fields}, theo chế độ {mode} nhé.",
    "MiMi, scan {journals} catalog journals for {fields} using {mode}.",
    "MiMi，請用「{mode}」模式搜尋 {fields} 的 {journals} 本目錄期刊。")
add("chat_sc_field_start_estimated", "MiMi, dùng OpenAlex quét {fields} theo chế độ {mode} nhé.",
    "MiMi, scan {fields} on OpenAlex in {mode} mode.", "MiMi，請以「{mode}」模式在 OpenAlex 掃描 {fields}。")
add("ev_sc_field_start", "Quét {fields} theo chế độ {mode} ({journals} tạp chí trong danh mục).",
    "Scanning {fields} using {mode} ({journals} catalog journals).", "以「{mode}」模式搜尋 {fields}（目錄內有 {journals} 本期刊）。")
add("sc_pop_field", "Lĩnh vực: {field}", "Field: {field}", "領域：{field}")
add("sc_abstract_lookup", "Đang tìm tóm tắt công khai…", "Searching for a public abstract…", "正在查找公開摘要…")
add("sc_draft_locked", "Tạm khóa tóm tắt Lý do nghiên cứu vì chưa có API key AI. Xem hướng dẫn ở Chế độ miễn phí & kết nối.",
    "Study rationale summaries are locked because no AI API key is set. See Free mode & connections for setup.",
    "因尚未設定 AI API key，研究動機摘要已暫停。請至「免費模式與連線」查看說明。")
add("sc_draft_no_evidence", "Bài báo chưa công khai tóm tắt nên chưa thể tóm tắt Lý do nghiên cứu.",
    "No public abstract is available, so the study rationale cannot be summarized yet.", "此論文沒有公開摘要，暫時無法摘要研究動機。")
add("sc_metadata_excerpt", "Đoạn mô tả công khai", "Public description excerpt", "公開簡介摘錄")
add("sc_hover_motivation", "Lý do nghiên cứu", "Study rationale", "研究動機")
add("sc_hover_snippet", "Tóm tắt nhanh", "Quick summary", "快速摘要")
add("sc_hover_topics", "🏷️ Chủ đề", "🏷️ Topics", "🏷️ 主題")
add("sc_hover_ai", "Bấm để xem chi tiết và tạo Lý do nghiên cứu AI", "Click for details and AI study rationale", "點擊檢視詳情並以 AI 摘要研究動機")
add("sc_hover_abstract", "Bấm để xem tóm tắt đầy đủ", "Click to read the full abstract", "點擊檢視完整摘要")
add("sc_hover_doi", "Chưa có tóm tắt · Bấm để xem DOI", "No abstract yet · Click to view DOI", "尚無摘要 · 點擊檢視 DOI")
add("sc_s2_tldr", "TL;DR · Semantic Scholar", "TL;DR · Semantic Scholar", "TL;DR · Semantic Scholar")

add("s4_scope", "Phạm vi tổng quan", "Review scope", "文獻回顧範圍")
add("s4_all_papers", "Tất cả bài", "All papers", "所有論文")
add("s4_tab_table", "Bảng và nhật ký", "Table and log", "表格與紀錄")
add("s4_tab_thematic", "Bản đồ chủ đề", "Thematic map", "主題圖")
add("s4_tab_evidence", "Bằng chứng", "Evidence", "證據")
add("s4_tab_gaps", "Thẻ khoảng trống", "Gap cards", "缺口卡")
add("s4_no_papers", "Phạm vi này chưa có bài nào.", "There are no papers in this scope.", "此範圍內沒有論文。")
add("s4_openalex_only", "Tìm kiếm chỉ dùng OpenAlex.", "The search used OpenAlex only, not Scopus or Web of Science.",
    "搜尋資料庫僅使用 OpenAlex。")

add("s4_th_project", "Tạo dự án để lập bản đồ chủ đề.", "Create a project to build a thematic map.", "請建立專案以製作主題圖。")
add("s4_th_project_pick", "Dự án của bản đồ", "Map project", "主題圖專案")
add("s4_th_create", "Tạo bảng chủ đề", "Create thematic table", "建立主題表")
add("s4_th_table", "Bảng ma trận", "Matrix table", "矩陣表")
add("s4_th_roles", "Gán vai trò cho cột", "Map column roles", "對應欄位用途")
add("s4_th_char1", "Đặc điểm 1", "Characteristic 1", "特徵一")
add("s4_th_char2", "Đặc điểm 2", "Characteristic 2", "特徵二")
add("s4_th_lens", "Góc nhìn", "Lens", "分析視角")
add("s4_th_subcluster", "Nhóm nhỏ", "Sub-cluster", "子群組")
add("s4_th_cluster", "Nhóm chủ đề", "Cluster", "主題群組")
add("s4_th_theory", "Lý thuyết", "Theory", "理論")
add("s4_th_seeds", "Danh sách nhóm nhỏ gợi ý (mỗi dòng một tên)", "Starter sub-clusters (one per line)", "預設子群組（每行一個）")
add("s4_th_no_pdf", "Thêm PDF vào dự án để lập bản đồ.", "Attach PDFs to the project to build its map.", "請將 PDF 加入專案以建立主題圖。")
add("s4_th_view", "Đặc điểm hiển thị", "Characteristic to show", "顯示的特徵")
add("s4_th_consolidate", "Gộp nhóm nhỏ", "Consolidate sub-clusters", "整合子群組")
add("s4_th_group_count", "{name} · {n} bài", "{name} · {n} papers", "{name}・{n} 篇")
add("s4_th_health", "{n_clusters} nhóm chủ đề · {n_subclusters} nhóm nhỏ",
    "{n_clusters} clusters · {n_subclusters} sub-clusters", "{n_clusters} 個主題群組・{n_subclusters} 個子群組")
add("s4_th_few_clusters", "Ít hơn 4 nhóm với ít nhất 10 bài đã xếp nhóm.",
    "Fewer than 4 clusters across at least 10 assigned papers.", "至少 10 篇已分組的論文集中於少於 4 個群組。")
add("s4_th_many_clusters", "Có hơn 8 nhóm chủ đề.", "More than 8 clusters.", "主題群組超過 8 個。")
add("s4_th_big_subcluster", "Nhóm nhỏ lớn: {names}", "Large sub-clusters: {names}", "規模偏大的子群組：{names}")
add("s4_th_variable_only", "Hơn 80% bài đã ghi góc nhìn tập trung vào biến số.",
    "More than 80% of papers with a lens use a variable lens.", "超過 80% 已標記視角的論文採用變數視角。")
add("s4_th_unassigned", "{n} bài chưa xếp đủ nhóm.", "{n} papers have incomplete assignments.", "{n} 篇論文尚未完成分組。")
add("s4_th_pin", "Ghim nhóm cho nghiên cứu của tôi", "Pin my study", "釘選我的研究群組")
add("s4_th_none", "Không ghim", "None", "無")
add("s4_th_gap_note", "Ghi chú khoảng trống · {name}", "Gap note · {name}", "研究缺口備註・{name}")
add("s4_th_start_card", "Tạo thẻ khoảng trống", "Start a gap card", "建立缺口卡")
add("s4_th_download", "Tải dàn ý trích dẫn (.md)", "Download citation skeleton (.md)", "下載引文大綱（.md）")
add("s4_th_cleanup", "Xem trước chuẩn hóa định dạng", "Preview formatting cleanup", "預覽格式整理")
add("s4_th_paper", "Bài báo", "Paper", "論文")
add("s4_th_column", "Cột", "Column", "欄位")
add("s4_th_before", "Trước", "Before", "整理前")
add("s4_th_after", "Sau", "After", "整理後")
add("s4_th_apply", "Áp dụng chuẩn hóa", "Apply cleanup", "套用整理")
add("s4_th_undo", "Hoàn tác chuẩn hóa", "Undo cleanup", "復原整理")

add("s4_ev_matching", "Các bài được nhóm theo tên biến trùng nhau, bỏ qua khác biệt viết hoa và số nhiều đơn giản.",
    "Constructs match by name, ignoring case and simple plurals.", "依構念名稱配對，忽略大小寫及簡單的複數差異。")
add("s4_ev_empty", "Chưa có giả thuyết ghi cả X và Y.", "No hypotheses name both X and Y yet.", "目前沒有同時標明 X 和 Y 的假設。")
add("s4_ev_outcomes", "Tần suất và năm nghiên cứu theo Y", "Outcome frequency and recency", "結果變數的頻率與研究年份")
add("s4_ev_pick", "Chọn Y", "Choose an outcome (Y)", "選擇結果變數（Y）")
add("s4_ev_predictors", "Các biến X đã kiểm định với Y đã chọn", "Predictors tested with the selected outcome", "與所選結果變數共同檢驗的預測變數")
add("s4_ev_conflicts", "Kết quả mâu thuẫn (xem dấu +/− trong trích dẫn)",
    "Outcome conflicts (check the quote for the +/− sign)", "結果不一致（請核對引文中的正負號）")
add("s4_ev_no_conflicts", "Chưa thấy kết quả mâu thuẫn giữa các bài.", "No outcome conflicts across papers.", "各篇論文之間未發現結果不一致。")
add("s4_ev_page", "Trang {page}", "Page {page}", "第 {page} 頁")
add("s4_ev_x", "Biến dự báo (X)", "Predictor (X)", "預測變數（X）")
add("s4_ev_y", "Kết quả (Y)", "Outcome (Y)", "結果變數（Y）")
add("s4_ev_papers", "Số bài", "Papers", "論文數")
add("s4_ev_hyps", "Số giả thuyết", "Hypotheses", "假設數")
add("s4_ev_first_year", "Năm đầu", "First year", "最早年份")
add("s4_ev_latest_year", "Năm gần nhất", "Latest year", "最近年份")
add("s4_ev_emerging", "Mới nổi", "Emerging", "新興")

add("s4_card_cluster", "Nhóm chủ đề · {name}", "Cluster · {name}", "主題群組・{name}")
add("s4_card_pillars", "Trụ cột đóng góp", "Contribution pillars", "研究貢獻支柱")
add("s4_pillar_theory", "Lý thuyết", "Theory", "理論")
add("s4_pillar_contradiction", "Mâu thuẫn", "Contradiction", "矛盾")
add("s4_pillar_new_variable", "Biến mới", "New variable", "新變數")
add("s4_pillar_measurement", "Đo lường", "Measurement", "衡量")
add("s4_pillar_context", "Bối cảnh", "Context", "情境")
add("s4_pillar_method", "Phương pháp", "Method", "方法")
add("s4_card_problem", "Đặt lại vấn đề", "Problematization", "問題化")
add("s4_prob_pattern", "Mẫu hình quan sát được", "Observed pattern", "觀察到的模式")
add("s4_prob_assumption", "Giả định hiện có", "Existing assumption", "既有假設")
add("s4_prob_tension", "Điểm mâu thuẫn", "Tension", "張力")
add("s4_prob_alternative", "Cách lý giải khác", "Alternative explanation", "替代解釋")
add("s4_lint_first_study", "Kiểm tra tuyên bố nghiên cứu đầu tiên và nêu phạm vi đối chiếu.",
    "Check the first-study claim and specify the scope of the comparison.", "查證首篇研究的主張，並說明比較範圍。")
add("s4_lint_rarely_studied", "Giải thích vì sao chủ đề ít được nghiên cứu lại quan trọng.",
    "Explain why the scarcity of research matters.", "說明研究稀少的原因及其重要性。")
add("s4_lint_simple_addition", "Giải thích biến mới thay đổi cách lý giải như thế nào.",
    "Explain how the addition changes the explanation.", "說明新增變數如何改變既有解釋。")
add("s4_lint_integrates_no_reason", "Giải thích vì sao cần kết hợp các lý thuyết.",
    "Explain why the theories need to be combined.", "說明整合理論的理由。")
add("s4_lint_context_only", "Nêu bối cảnh mới làm thay đổi dự đoán hoặc cách lý giải nào.",
    "Specify which prediction or explanation changes in the new context.", "說明新情境會改變哪項預測或解釋。")
add("s4_lint_software_as_method", "Mô tả phương pháp phân tích và phần mềm dùng để thực hiện.",
    "Describe the analysis method and the software used to implement it.", "說明分析方法及用來執行分析的軟體。")
add("s4_lint_pillar_count", "Chọn 2 đến 3 trụ cột phù hợp với đóng góp.",
    "Choose 2 to 3 pillars that support the contribution.", "選擇 2 至 3 項支持研究貢獻的支柱。")

add("rd_expand", "Mở rộng khung đọc (ẩn thanh bên và thanh trên)",
    "Expand reading view (hide sidebar and top bar)", "展開閱讀區（隱藏側邊欄與頂端列）")
add("rd_restore", "Hiện lại thanh bên và thanh trên",
    "Show sidebar and top bar again", "恢復顯示側邊欄與頂端列")

add("rm_create_table_inline", "Tạo bảng ghi chú", "Create note table", "建立筆記表")
add("rm_tpl_tccm_title", "Mẫu tổng quan lý thuyết", "Theory review template", "理論回顧範本")
add("rm_tpl_tccm_cols", "Lý thuyết · Bối cảnh · Biến · Phương pháp · Phát hiện · Hạn chế",
    "Theory · Context · Variables · Method · Findings · Limitations",
    "理論 · 情境 · 變數 · 方法 · 發現 · 限制")
add("rm_tpl_quant_title", "Mẫu nghiên cứu định lượng", "Quantitative study template", "量化研究範本")
add("rm_tpl_quant_cols", "Giả thuyết · IV/DV · Trung gian · Mẫu · Phân tích · Phát hiện · Hạn chế",
    "Hypotheses · IV/DV · Mediator · Sample · Analysis · Findings · Limitations",
    "假設 · IV/DV · 中介 · 樣本 · 分析 · 發現 · 限制")
add("rm_tpl_custom_title", "Tự chọn cột", "Custom columns", "自訂欄位")
add("rm_tpl_custom_cols", "Tự chọn từ 1 đến 16 cột", "Choose 1 to 16 custom columns", "自訂 1 至 16 個欄位")
add("rm_tpl_use_btn", "Dùng mẫu này", "Use this template", "套用此範本")
add("rm_preset_iv_dv", "Biến độc lập / phụ thuộc (IV/DV)", "Independent / Dependent variables (IV/DV)",
    "自變數／依變數 (IV/DV)")
add("rm_preset_mediator", "Biến trung gian", "Mediator", "中介變數")

add("s4_log_expander", "Nhật ký tìm & lọc · {kept} bài giữ lại · {read} bài đã đọc",
    "Search & screening log · {kept} kept · {read} read", "搜尋與篩選紀錄 · 保留 {kept} 篇 · 已讀 {read} 篇")
add("s4_matrix_pick", "Nguồn bảng ghi chú", "Note table source", "筆記表來源")
add("s4_matrix_legacy", "Bảng tổng quan mặc định", "Default overview table", "預設總覽表")
add("s4_more_exports", "Xuất khác", "More exports", "其他匯出")
add("s4_card_deep_check", "Kiểm tra lập luận chuyên sâu (tùy chọn) · {n} mục đã điền",
    "Deep argument check (optional) · {n} filled", "進階論證檢核（選填）· 已填 {n} 項")
add("lr_no_leads", "Mở Đọc bài chính, chọn bảng ghi chú và điền cột Hạn chế.",
    "Open Step 3, choose a note table and fill a Limitations column.",
    "請開啟步驟 3，選擇筆記表並填寫「限制」欄位。")

add("set_optional_sjr", "Tùy chọn · Dữ liệu xếp hạng tạp chí SJR (.csv)",
    "Optional · SJR journal rankings (.csv)", "選用 · SJR 期刊排名資料（.csv）")
add("set_optional_proxy", "Tùy chọn · Liên kết thư viện trường (EZproxy)",
    "Optional · University library link (EZproxy)", "選用 · 學校圖書館代理連結（EZproxy）")
add("set_optional_zotero", "Tùy chọn · Kết nối Zotero", "Optional · Zotero connection", "選用 · Zotero 連線")
add("set_optional_classic", "Tùy chọn · Giao diện cũ 7 tab", "Optional · Classic 7-tab interface", "選用 · 舊版 7 分頁介面")

# Screen 3 redesign, batch R1
add("rm_back_project", "Dự án", "Project", "專案")
add("rm_assign_help", "Bôi đen một đoạn trong PDF rồi bấm để ghi vào cột đang chọn.",
    "Select text in the PDF, then click to write it into the active column.", "先在 PDF 中選取文字，再點擊寫入目前所選欄位。")
add("rm_progress_help", "{done}/{total} cột đã có ghi chép. Bấm để xem hoặc sửa.",
    "{done}/{total} columns have notes. Click to view or edit.", "已有 {done}/{total} 個欄位填寫筆記，點擊檢視或修改。")
add("rm_act_overview", "Mở tổng quan dự án", "Open project overview", "開啟專案總覽")
add("rm_act_manage_pdf", "Quản lý / thay PDF", "Manage / replace PDF", "管理／更換 PDF")
add("rm_pdf_select_first", "Hãy bôi đen một đoạn trong PDF trước.", "Select text in the PDF first.", "請先在 PDF 中選取一段文字。")

# Screen 3 redesign, batch R2: PDF right-click menu
add("rm_pdf_menu_assign_last", "Gán vào cột đang chọn", "Assign to active column", "填入目前欄位")
add("rm_pdf_menu_assign_to", "Gán vào cột…", "Assign to column…", "填入指定欄位…")
add("rm_pdf_menu_note", "Gán kèm ghi chú của tôi", "Assign with my note", "附上筆記並填入")
add("rm_pdf_menu_note_placeholder", "Ghi chú một dòng, Enter để lưu", "One-line note, press Enter to save", "單行筆記，按 Enter 儲存")
add("rm_pdf_menu_highlight_only", "Chỉ tô sáng", "Highlight only", "僅反白標示")
add("rm_pdf_menu_key_quote", "Đánh dấu trích dẫn chính", "Mark as key quote", "標記為重要引文")
add("rm_pdf_menu_copy_cite", "Sao chép kèm trích dẫn", "Copy with citation", "複製並附引註")
add("rm_pdf_menu_copy_prompt", "Sao chép thành prompt AI", "Copy as AI prompt", "複製為 AI 提示詞")
add("rm_pdf_menu_translate", "Dịch (mở trình duyệt)", "Translate (opens browser)", "翻譯（開啟瀏覽器）")
add("rm_pdf_menu_scholar", "Google Scholar (mở trình duyệt)", "Google Scholar (opens browser)", "Google 學術（開啟瀏覽器）")
add("rm_pdf_menu_remove", "Xóa tô sáng và đoạn trong bảng", "Remove highlight and table excerpt", "移除反白標示與表格摘錄")
add("rm_pdf_copied", "Đã sao chép.", "Copied.", "已複製。")
add("rm_pdf_copy_failed", "Trình duyệt không cho sao chép.", "Browser blocked clipboard access.", "瀏覽器封鎖了剪貼簿複製權限。")
add("rm_pdf_truncated", "Đoạn dài đã được cắt bớt khi mở trang web.", "Long text was shortened when opening the web page.", "文字過長，開啟網頁時已自動截短。")
add("rm_pdf_prompt_paper", "Bài báo", "Paper", "論文")
add("rm_pdf_prompt_page", "Trang PDF", "PDF page", "PDF 頁碼")
add("rm_pdf_prompt_quote", "Trích đoạn", "Excerpt", "引文摘錄")
add("rm_toast_marked", "Đã lưu phần tô sáng (p.{page}).", "Highlight saved (p.{page}).", "已儲存反白標示 (p.{page})。")

# Screen 3 redesign, batch R3: reading map
add("rm_map_tab", "Bản đồ mục", "Section map", "章節地圖")
add("rm_map_notes", "Ghi chép ({n})", "Notes ({n})", "筆記（{n}）")
add("rm_map_summary", "{done}/{total} cột · {excerpts} đoạn trích", "{done}/{total} columns · {excerpts} excerpts",
    "{done}/{total} 欄 · {excerpts} 段摘錄")
add("rm_map_empty", "trống", "empty", "空白")
add("rm_map_empty_columns", "Cột còn trống", "Empty columns", "尚未填寫欄位")
add("rm_map_all", "Tất cả", "All", "全部")
add("rm_map_no_notes", "Chưa có ghi chép cho bài này.", "No notes for this paper yet.", "這篇論文尚無筆記。")
add("rm_suggest", "Gợi ý: {col}", "Suggested: {col}", "建議：{col}")
add("rm_suggest_help", "Mục đang đọc thường điền vào cột này. Bấm để chọn.",
    "This section usually maps to this column. Click to select.", "目前閱讀章節通常對應此欄位，點擊即可切換。")
# Matching words only (all three languages are searched), comma separated.
add("rm_suggest_words_method", "phương pháp,mẫu,dữ liệu", "method,sample,data,participant", "方法,樣本,資料,數據")
add("rm_suggest_words_limits", "hạn chế,hướng nghiên cứu", "limitation,future", "限制,未來")

# Screen 3 redesign, batch R4: paper warmth
add("rm_tone_label", "Màu nền PDF", "PDF background", "PDF 紙張色調")
add("rm_tone_white", "Trắng", "White", "白色")
add("rm_tone_warm", "Ấm", "Warm", "暖色")
add("rm_tone_dim", "Dịu", "Dim", "柔暗")
