"""Batch 5 Scout and navigation labels."""

from ui.v2.i18n import LANG_NAMES

_LABELS = {
    "nav_scout": ("1. Tìm & chọn bài", "1. Scout & Shortlist", "1. 搜尋與篩選"),
    "nav_reader": ("3. Đọc bài chính", "3. Key Paper Reader", "3. 精讀關鍵論文"),
    "nav_matrix_studio": ("4. Tinh chỉnh & Xuất", "4. Refine & Export", "4. 整理與匯出"),
    "nav_section_workspace": ("Quy trình 4 bước", "4-step workflow", "四步驟流程"),
    "b5_start": ("Bắt đầu", "Start", "從這開始"),
    "b5_idea": ("Trò chuyện ý tưởng", "Idea chat", "構想對話"),
    "b5_field": ("Tìm theo lĩnh vực", "Field scan", "依領域搜尋"),
    "b5_history": ("Lịch sử ({n})", "History ({n})", "紀錄 ({n})"),
    "b5_mode": ("Chế độ tìm bài", "Scout mode", "搜尋模式"),
    "b5_free": ("Chế độ miễn phí · {n}/4 nguồn", "Free mode · {n}/4 sources", "免費模式 · {n}/4 來源"),
    "b5_free_notice": ("Một số nguồn chưa kết nối.", "Some sources are disconnected.", "部分來源尚未連線。"),
    "b5_details": ("Xem chi tiết", "Details", "詳情"),
    "b5_start_chat": ("Bắt đầu trò chuyện →", "Start a chat →", "開始對話 →"),
    "b5_start_field": ("Mở quét lĩnh vực →", "Open field scan →", "開啟領域掃描 →"),
    "b5_empty": ("Chưa có phiên nào. Kết quả đã lưu sẽ nằm ở “Lịch sử”.",
                 "No sessions yet. Saved results will appear under “History”.",
                 "尚無任何工作階段。已儲存的結果會出現在「紀錄」。"),
    "b5_save": ("Lưu {n} bài đã chọn{arrow}", "Save {n} picks{arrow}", "儲存 {n} 篇{arrow}"),
    "b5_save_one": ("Lưu 1 bài đã chọn →", "Save 1 pick →", "儲存 1 篇 →"),
    "b5_picked": ("Đã chọn", "Picked", "已選"),
    "b5_match": ("Khớp chủ đề", "Topic fit", "主題相符"),
    "b5_match_help": ("Cần khóa AI để chấm", "Needs an AI key to score", "需要 AI 金鑰才能評分"),
    "b5_result_one": ("{n}/{total} bài", "{n}/{total} paper", "{n}/{total} 篇"),
    "b5_title_help": ("Bấm tên bài để xem và chọn Giữ", "Click a title to view and Keep", "點選標題以檢視並保留"),
    "b5_pdf": ("Có PDF miễn phí", "Free PDF available", "有免費 PDF"),
    "b5_year": ("Năm: {a}–{b}", "Year: {a}–{b}", "年份：{a}–{b}"),
    "b5_title_filter": ("Lọc theo tên bài", "Filter by title", "依標題篩選"),
    "b5_queries": ("Truy vấn ({n})", "Queries ({n})", "查詢 ({n})"),
    "b5_saved": ("Đã lưu {n} bài vào “Chưa xếp dự án”.", "Saved {n} papers to “Unsorted”.",
                 "已將 {n} 篇存入「未分類」。"),
    "b5_saved_one": ("Đã lưu 1 bài vào “Chưa xếp dự án”.", "Saved 1 paper to “Unsorted”.",
                     "已將 1 篇存入「未分類」。"),
    "b5_open_library": ("Mở Thư viện →", "Open Library →", "開啟文獻庫 →"),
    "b5_new_search": ("Cuộc trò chuyện mới", "New conversation", "新對話"),
    "b5_keep_picking": ("Chọn tiếp", "Keep picking", "繼續挑選"),
    "b5_examples": ("Ví dụ:", "Examples:", "範例："),
}

B5_TEXT = {language: {key: labels[index] for key, labels in _LABELS.items()}
           for index, language in enumerate(LANG_NAMES)}
