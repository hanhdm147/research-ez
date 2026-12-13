"""Batch 5 Scout and navigation labels."""

from ui.v2.i18n import LANG_NAMES

_LABELS = {
    "nav_scout": ("1. Tìm & chọn bài", "1. Scout & Shortlist", "1. 搜尋與篩選"),
    "nav_reader": ("3. Đọc bài chính", "3. Key Paper Reader", "3. 精讀關鍵論文"),
    "nav_matrix_studio": ("4. Tinh chỉnh & Xuất", "4. Refine & Export", "4. 整理與匯出"),
    "nav_section_workspace": ("Quy trình 4 bước", "4-step workflow", "四步驟流程"),
    "b5_start": ("Bắt đầu", "Start", "開始"),
    "b5_idea": ("Trò chuyện ý tưởng", "Idea chat", "構想對話"),
    "b5_field": ("Tìm theo lĩnh vực", "Field scan", "依領域搜尋"),
    "b5_history": ("Lịch sử ({n})", "History ({n})", "紀錄（{n}）"),
    "b5_mode": ("Chế độ tìm bài", "Search mode", "搜尋模式"),
    "b5_free": ("Chế độ miễn phí · {n}/4 nguồn", "Free mode · {n}/4 sources", "免費模式 · {n}/4 來源"),
    "b5_free_notice": ("Một số nguồn chưa kết nối.", "Some sources are not connected.", "部分來源尚未連線。"),
    "b5_details": ("Xem chi tiết", "View details", "檢視詳情"),
    "b5_start_chat": ("Bắt đầu trò chuyện →", "Start chatting →", "開始對話 →"),
    "b5_start_field": ("Mở quét lĩnh vực →", "Open field scan →", "開啟領域掃描 →"),
    "b5_empty": ("Chưa có phiên nào. Kết quả đã lưu sẽ nằm ở “Lịch sử”.",
                 "No sessions yet. Saved results appear in “History”.",
                 "尚無任何工作階段，已儲存的結果會顯示在「紀錄」。"),
    "b5_save": ("Lưu {n} bài đã chọn{arrow}", "Save {n} picks{arrow}", "儲存 {n} 篇已選{arrow}"),
    "b5_save_one": ("Lưu 1 bài đã chọn →", "Save 1 pick →", "儲存 1 篇已選 →"),
    "b5_picked": ("Đã chọn", "Selected", "已選"),
    "b5_match": ("Khớp chủ đề", "Topic match", "主題相符"),
    "b5_match_help": ("Cần API key AI để chấm", "Needs AI API key to score", "需 AI API key 才能評分"),
    "b5_result_one": ("{n}/{total} bài", "{n}/{total} paper", "{n}/{total} 篇"),
    "b5_title_help": ("Bấm tên bài để xem và chọn Giữ", "Click a title to preview and click Keep", "點擊篇名檢視詳情並選擇保留"),
    "b5_pdf": ("Có PDF miễn phí", "Free PDF available", "有免費 PDF"),
    "b5_year": ("Năm: {a}–{b}", "Year: {a}–{b}", "年份：{a}–{b}"),
    "b5_title_filter": ("Lọc theo tên bài", "Filter by title", "依篇名篩選"),
    "b5_queries": ("Truy vấn ({n})", "Queries ({n})", "查詢（{n}）"),
    "b5_saved": ("Đã lưu {n} bài vào “Chưa xếp dự án”.", "Saved {n} papers to “Unsorted”.",
                 "已將 {n} 篇論文儲存至「未分類」。"),
    "b5_saved_one": ("Đã lưu 1 bài vào “Chưa xếp dự án”.", "Saved 1 paper to “Unsorted”.",
                     "已將 1 篇論文儲存至「未分類」。"),
    "b5_open_library": ("Mở Thư viện →", "Open Library →", "開啟文獻庫 →"),
    "b5_new_search": ("Cuộc trò chuyện mới", "New conversation", "開新對話"),
    "b5_keep_picking": ("Chọn tiếp", "Keep picking", "繼續挑選"),
    "b5_examples": ("Ví dụ:", "Examples:", "範例："),
}

B5_TEXT = {language: {key: labels[index] for key, labels in _LABELS.items()}
           for index, language in enumerate(LANG_NAMES)}
