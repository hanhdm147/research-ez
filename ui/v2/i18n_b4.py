"""Batch 4 translations (Reader R-00..R-08, Matrix Studio M-08, Library L-01..L-09) in Vietnamese, English,
and Traditional Chinese. Same tuple format as i18n_studio.py; ui/v2/common.py merges B4_TEXT into V2_TEXT.

Popover labels carry no "▾": st.popover draws its own open/close arrow next to the label."""

from ui.v2.i18n import EN, VI, ZH

_LABELS = {
    # R-02 / M-08: one label for a custom column on Screen 3 and Screen 4 (ui.v2.common.column_label)
    "b4_col_label": ("C{n} · {name}", "C{n} · {name}", "C{n} · {name}"),
    "b4_col_number": ("C{n}", "C{n}", "C{n}"),
    # R-01: one-line Reader header
    "b4_table_label": ("Bảng: {name}", "Table: {name}", "筆記表：{name}"),
    "b4_tab_read": ("Đọc bài", "Read paper", "閱讀論文"),
    "b4_tab_notes": ("Bảng ghi chú ({n})", "Note table ({n})", "筆記表（{n}）"),
    # R-04: active column row
    "b4_assigning_to": ("Đang gán vào", "Assigning to", "目前填入"),
    "b4_assign": ("Gán", "Assign", "填入"),
    "b4_assign_progress": ("{x}/{n} cột", "{x}/{n} columns", "{x}/{n} 欄"),
    "b4_assign_progress_one": ("{x}/{n} cột", "{x}/{n} column", "{x}/{n} 欄"),
    # R-07: Notes tab toolbar
    "b4_table_menu": ("Bảng", "Table", "表格"),
    "b4_export_menu": ("Xuất", "Export", "匯出"),
    "b4_save_changes": ("Lưu thay đổi ({n})", "Save changes ({n})", "儲存變更（{n}）"),
    "b4_search_table": ("Tìm trong bảng", "Search in table", "搜尋表格內容"),
    "b4_search_none": ("Không có bài nào khớp.", "No matching papers.", "沒有符合的論文。"),
    "b4_go_refine": ("Sang Tinh chỉnh & Xuất →", "Go to Refine & Export →", "前往整理與匯出 →"),
    # R-08: Reader empty states
    "b4_no_pdf_title": ("Bài này chưa có file PDF", "This paper has no PDF yet", "這篇論文尚未附加 PDF"),
    "b4_upload_pdf": ("Tải PDF lên", "Upload PDF", "上傳 PDF"),
    "b4_find_free_pdf": ("Tìm PDF miễn phí", "Find free PDF", "尋找免費 PDF"),
    "b4_pick_other": ("Chọn bài khác", "Pick another paper", "選擇其他論文"),
    "b4_no_paper_title": ("Chưa có bài để đọc", "No papers to read yet", "尚無可閱讀的論文"),
    "b4_create_note_table": ("+ Tạo bảng ghi chú", "+ Create note table", "+ 建立筆記表"),
    "b4_create_table": ("Tạo bảng", "Create table", "建立表格"),
    # R-08 / L-07: a failed free-PDF download (FB-138)
    "b4_free_pdf_failed": ("Không tải được PDF miễn phí từ nguồn này. Bạn có thể thử lại sau hoặc tải file PDF lên.",
                           "Could not download a free PDF from this source. Try again later or upload your own PDF.",
                           "無法從此來源下載免費 PDF，請稍後再試或自行上傳 PDF。"),
    "b4_try_again": ("Thử lại", "Try again", "重試"),
    # R-05 / R-06: PDF component (passed to reader.js as labels)
    "b4_prev_page_text": ("‹ Trang trước", "‹ Previous page", "‹ 上一頁"),
    "b4_next_page_text": ("Trang sau ›", "Next page ›", "下一頁 ›"),
    "b4_page_of": ("Trang {p} / {n}", "Page {p} / {n}", "第 {p} / {n} 頁"),
    "b4_map_with_quotes": ("Mục có trích dẫn", "Sections with quotes", "含摘錄章節"),
    # L-01: one-line Library header
    "b4_lib_title": ("Thư viện", "Library", "文獻庫"),
    "b4_all_projects": ("Tất cả dự án", "All projects", "所有專案"),
    "b4_project_picker": ("Dự án", "Project", "專案"),
    "b4_papers": ("Bài báo", "Papers", "論文"),
    "b4_expand_citations": ("Mở rộng trích dẫn", "Expand citations", "引文拓展"),
    "b4_view_switch": ("Chế độ xem", "View", "檢視模式"),
    "b4_new_project": ("+ Dự án mới", "+ New project", "+ 新增專案"),
    "b4_add_papers": ("+ Thêm bài", "+ Add papers", "+ 新增論文"),
    # L-02: status chips
    "b4_chips": ("Lọc theo trạng thái", "Filter by status", "依狀態篩選"),
    "b4_chip_all": ("Tất cả", "All", "全部"),
    "b4_chip_has_pdf": ("Có PDF · {n}", "Has PDF · {n}", "有 PDF · {n}"),
    "b4_chip_no_pdf": ("Thiếu PDF · {n}", "No PDF · {n}", "缺 PDF · {n}"),
    "b4_chip_key": ("⭐ Bài chính · {n}", "⭐ Key papers · {n}", "⭐ 關鍵論文 · {n}"),
    "b4_chip_unread": ("Chưa đọc · {n}", "Unread · {n}", "未讀 · {n}"),
    # L-03
    "b4_more_filters": ("Bộ lọc thêm", "More filters", "更多篩選"),
    # L-04: compact rows
    "b4_read_arrow": ("Đọc →", "Read →", "閱讀 →"),
    "b4_get_pdf": ("Lấy PDF", "Get PDF", "取得 PDF"),
    "b4_details": ("Chi tiết", "Details", "詳情"),
    "b4_pdf_ok": ("Có PDF", "Has PDF ✓", "有 PDF"),
    "b4_pdf_missing": ("Thiếu PDF", "No PDF", "缺 PDF"),
    "b4_row_more": ("Thêm thao tác", "More actions", "更多操作"),
    # L-06
    "b4_import_zotero": ("Nhập từ Zotero", "Import from Zotero", "從 Zotero 匯入"),
    "b4_upload_pdfs": ("Tải PDF lên", "Upload PDFs", "上傳 PDF"),
    # L-09: empty Library
    "b4_lib_empty_title": ("Thư viện còn trống", "Library is empty", "文獻庫尚無論文"),
    "b4_create_first_project": ("+ Tạo dự án đầu tiên", "+ Create first project", "+ 建立第一個專案"),
    "b4_find_step1": ("Tìm bài ở bước 1", "Find papers in Step 1", "前往第 1 步搜尋論文"),
}

B4_TEXT = {
    lang: {key: labels[index] for key, labels in _LABELS.items()}
    for index, lang in enumerate((VI, EN, ZH))
}
