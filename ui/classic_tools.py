# app.py
"""Research EZ — Streamlit app.

Sidebar: OpenRouter key (main, free models) + Gemini key (backup), each with Save / Remove,
a key check, and model selection.
"""

import io
import json
import math
import os
import queue
import threading
import time
from typing import Dict, List, Optional, Tuple

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv, set_key, unset_key

from pathlib import Path

from core.db import (delete_paper, doi_owner, get_paper, paper_counts, rename_paper, update_paper_info)
from core.db import list_approved_gaps, list_research_models
from core.db import (approved_relationships, list_constructs, list_variables, rename_construct, save_variables,
                     set_construct_definition)
from core.llm import LLMUnavailable
from core.cleanup import delete_preview
from core.norm_jobs import run_norm_worker
from core.normalize import BATCH_SIZE, FAMILY_BATCH, collect_variables, suggest_constructs, suggest_families
from core.db import (family_map, list_families, rename_family, save_construct_families,
                     set_family_definition)
from core.db import (approve_verified, count_approved, delete_candidates, get_page_text, library_dois,
                     list_candidates, save_candidates, update_relationships)
from core.review import highlight_quote, review_changes
from ui.model_view import render_model
from ui.api_settings import API_TEXT, current_api_settings, fetch_openalex_budget, render_api_settings
from core import openalex
from core.db import (count_relationships, existing_citekeys, find_by_hash, init_db, list_papers,
                     list_relationships, mark_extracted, save_paper_meta, update_original_path)
from core.extract import extract_paper_data
from core.ingest import ingest_pdf
from core.local_files import (default_source_dirs, find_original, open_file, original_exists,
                               parse_dirs, pick_files_dialog, reveal_in_folder)
from core.paper_id import detect_metadata, file_sha256, find_doi_by_title, make_citekey

ENV_PATH = ".env"
if not os.path.exists(ENV_PATH):
    open(ENV_PATH, "a", encoding="utf-8").close()  # set_key needs the file to exist
load_dotenv(ENV_PATH, override=True)
init_db()  # creates tables / adds new columns if needed
PAPERS_DIR = Path("data/papers")
PAPERS_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================ localization
LANGUAGES = {
    "🇻🇳 Tiếng Việt": {
        "title": "🚀 RESEARCH EZ",
        "tab_ingest": "📑 Quản lý Papers",
        "tab_normalize": "🔀 Chuẩn hóa Biến",
        "tab_graph": "🕸️ Knowledge Graph",
        "tab_chat": "💬 Chat Tìm Gap",
        "tab1_header": "### 📥 Nạp và Phân tích Paper",
        "tab1_desc": "Nhập citekey của paper đã có trong database để AI bóc tách và chuẩn hóa.",
        "input_citekey": "Nhập Citekey:",
        "btn_process": "🚀 Bắt đầu Phân tích",
        "msg_need_key": "Chưa có API key. Hãy nhập ít nhất một key ở thanh bên.",
        "msg_busy": "⏳ Đang phân tích {key}. Các nút tạm khóa cho tới khi xong.",
        "msg_processing_norm": "⏳ Đang chuẩn hóa biến số...",
        "coming_soon": "Sẽ làm ở Bước {step} của guidebook.",
    },
    "🇬🇧 English": {
        "title": "🚀 RESEARCH EZ",
        "tab_ingest": "📑 Manage Papers",
        "tab_normalize": "🔀 Normalize Variables",
        "tab_graph": "🕸️ Knowledge Graph",
        "tab_chat": "💬 Chat for Gaps",
        "tab1_header": "### 📥 Ingest and Analyze Paper",
        "tab1_desc": "Enter the citekey of a paper in the database for AI extraction.",
        "input_citekey": "Enter Citekey:",
        "btn_process": "🚀 Start Analysis",
        "msg_need_key": "No API key yet. Please enter at least one key in the sidebar.",
        "msg_busy": "⏳ Analyzing {key}. Buttons are locked until it finishes.",
        "msg_processing_norm": "⏳ Normalizing variables...",
        "coming_soon": "Coming in Step {step} of the guidebook.",
    },
    "🇹🇼 繁體中文": {
        "title": "🚀 RESEARCH EZ",
        "tab_ingest": "📑 論文管理",
        "tab_normalize": "🔀 變數標準化",
        "tab_graph": "🕸️ 知識圖譜",
        "tab_chat": "💬 尋找研究缺口",
        "tab1_header": "### 📥 載入與分析論文",
        "tab1_desc": "輸入資料庫中的 citekey 進行 AI 提取與標準化。",
        "input_citekey": "輸入 Citekey:",
        "btn_process": "🚀 開始分析",
        "msg_need_key": "尚未設定 API Key。請在側邊欄至少輸入一個 Key。",
        "msg_busy": "⏳ 正在分析 {key}，完成前按鈕暫時鎖定。",
        "msg_processing_norm": "⏳ 正在標準化變數...",
        "coming_soon": "將在指南第 {step} 步完成。",
    },
}

# ---- strings for the upload section (added in v0.3)
UPLOAD_TEXT = {
    "🇻🇳 Tiếng Việt": {
        "up_pick": "🖥️ Chọn file từ máy", "up_pick_help": "Mở cửa sổ chọn file của Windows, nên app nhớ được vị trí file gốc (giống Zalo).",
        "up_pick_fail": "Không mở được cửa sổ chọn file: {err}",
        "up_browser": "Hoặc kéo-thả qua trình duyệt (app phải tự tìm file gốc)",
        "up_dup_path": "{name}: paper đã có ({key}), đã cập nhật vị trí file gốc.",
        "tab_analyze": "🧪 Phân tích Paper", "col_folder": "Thư mục",
        "src_dirs": "📁 Thư mục để tìm lại file gốc (cách nhau bằng dấu ;)",
        "src_dirs_help": "Trình duyệt không cho biết file nằm ở đâu, nên app tìm file trùng tên và trùng nội dung trong các thư mục này.",
        "open_tip": "Mở thư mục chứa file gốc", "missing_tip": "Không còn file gốc trên máy",
        "open_fail": "Không mở được file: {err}",
        "pg_prepare": "Đang chuẩn bị", "pg_extract": "Đang trích xuất quan hệ",
        "pg_save": "Đang lưu kết quả", "pg_done": "Hoàn tất",
        "col_journal": "Tạp chí", "col_year": "Năm", "col_title": "Tên paper",
        "col_authors": "Tác giả", "col_id": "ID", "col_extracted": "Đã nạp",
        "an_pick": "Chọn paper chưa nạp:", "an_type": "…hoặc gõ ID (ưu tiên nếu có):",
        "an_all_done": "Tất cả paper đã được nạp. Gõ ID nếu muốn nạp lại.",
        "an_not_found": "Không tìm thấy ID {key} trong thư viện.",
        "an_again": "Paper {key} đã nạp lúc {when}. Bấm phân tích sẽ nạp lại và ghi đè.",
        "an_again_short": "ℹ️ Paper này đã được phân tích lúc {when} ({n} quan hệ).",
        "dlg_title": "Phân tích lại paper?",
        "dlg_body": "Paper **{key}** đã được phân tích lúc {when} ({n} quan hệ). Phân tích lại sẽ **thay toàn bộ** các quan hệ này, kể cả dấu duyệt.",
        "dlg_yes": "🔁 Phân tích lại",
        "dlg_no": "Hủy",
        "timer": "⏱ Đã chạy **{elapsed}**",
        "timer_prev": " · lần trước paper này mất khoảng {prev}",
        "done_total": "🏁 Xong sau **{elapsed}**",
        "ev_prepared": "Đã đọc {pages} trang (bỏ phần tài liệu tham khảo), khoảng {tokens:,} token",
        "ev_try": "Gửi cho {provider} · {model} (lần thử {attempt}/{max})",
        "ev_waiting": "Đã gửi, đang chờ model đọc bài… (bước này thường lâu nhất)",
        "ev_stream": "Model đang viết kết quả: đã nhận {chars:,} ký tự, khoảng {rels} quan hệ…",
        "ev_answer": "{provider} · {model} trả lời xong sau {secs} giây: {rels} quan hệ",
        "ev_self_check": "Tự kiểm tra: sửa {fixed} nhãn/liên kết, bỏ {dropped} dòng trùng, đánh dấu {flagged} chỗ cần xem ({rels} quan hệ còn lại)",
        "ev_attempt_failed": "{provider} · {model}: thất bại sau {secs} giây ({err})",
        "ev_retry_wait": "Chờ {secs} giây rồi thử lại…",
        "ev_no_json_mode": "{model} không hỗ trợ chế độ JSON, gửi lại không dùng chế độ này",
        "ev_daily_quota": "{provider} · {model}: hết lượt miễn phí hôm nay, chuyển sang model tiếp theo",
        "ev_switch": "{provider} không dùng được ({err}). Chuyển sang Gemini",
        "ev_extracted": "Đã trích xuất bằng {provider} · {model}",
        "ev_saving": "Đang lưu và kiểm tra câu trích dẫn…",
        "ev_verified": "Kiểm tra trích dẫn: {ok} khớp, {fixed} đã sửa số trang, {bad} chưa khớp",
        "up_header": "### 📤 Tải paper lên",
        "up_label": "Chọn một hoặc nhiều file PDF:",
        "up_detect": "🔎 Nhận diện tác giả & năm",
        "up_detecting": "Đang nhận diện {name}...",
        "up_review": "Kiểm tra lại trước khi lưu. Có thể sửa tác giả, năm, tiêu đề hoặc ID.",
        "up_regen": "🔁 Tạo lại ID từ tác giả/năm",
        "up_save": "💾 Lưu vào thư viện",
        "up_saved": "Đã lưu {n} paper.",
        "up_dup_file": "{name}: file này đã có trong thư viện ({key}), bỏ qua.",
        "up_dup_key": "ID {key} đã tồn tại, đổi thành {new}.",
        "up_cancel": "Hủy",
        "lib_header": "### 📚 Thư viện paper",
        "lib_empty": "Chưa có paper nào. Hãy tải lên ở trên.",
        "an_header": "### 🧪 Phân tích paper",
        "an_select": "Chọn paper:",
    },
    "🇬🇧 English": {
        "up_pick": "🖥️ Choose files from computer", "up_pick_help": "Opens the system file window, so the app remembers where the original file is (like Zalo).",
        "up_pick_fail": "Could not open the file window: {err}",
        "up_browser": "Or drag and drop in the browser (the app must search for the original)",
        "up_dup_path": "{name}: paper already exists ({key}); its original location was updated.",
        "tab_analyze": "🧪 Analyze Paper", "col_folder": "Folder",
        "src_dirs": "📁 Folders to find the original file (separate with ;)",
        "src_dirs_help": "Browsers do not tell where a file is, so the app looks for a file with the same name and content in these folders.",
        "open_tip": "Open the folder of the original file", "missing_tip": "Original file is no longer on this computer",
        "open_fail": "Could not open the file: {err}",
        "pg_prepare": "Preparing", "pg_extract": "Extracting relationships",
        "pg_save": "Saving results", "pg_done": "Done",
        "col_journal": "Journal", "col_year": "Year", "col_title": "Title",
        "col_authors": "Authors", "col_id": "ID", "col_extracted": "Analyzed",
        "an_pick": "Choose a paper not analyzed yet:", "an_type": "…or type an ID (used if filled):",
        "an_all_done": "All papers are analyzed. Type an ID to analyze one again.",
        "an_not_found": "ID {key} is not in the library.",
        "an_again": "Paper {key} was analyzed at {when}. Running again will overwrite it.",
        "an_again_short": "ℹ️ This paper was analyzed at {when} ({n} relationships).",
        "dlg_title": "Analyze this paper again?",
        "dlg_body": "Paper **{key}** was analyzed at {when} ({n} relationships). Analyzing again will **replace all** of them, including approvals.",
        "dlg_yes": "🔁 Analyze again",
        "dlg_no": "Cancel",
        "timer": "⏱ Running for **{elapsed}**",
        "timer_prev": " · last time this paper took about {prev}",
        "done_total": "🏁 Finished in **{elapsed}**",
        "ev_prepared": "Read {pages} pages (reference list removed), about {tokens:,} tokens",
        "ev_try": "Sending to {provider} · {model} (attempt {attempt}/{max})",
        "ev_waiting": "Sent. Waiting for the model to read the paper… (usually the longest step)",
        "ev_stream": "The model is writing the result: {chars:,} characters received, about {rels} relationships…",
        "ev_answer": "{provider} · {model} answered in {secs} s: {rels} relationships",
        "ev_self_check": "Self-check: {fixed} labels/links fixed, {dropped} duplicate rows removed, {flagged} items flagged ({rels} relationships left)",
        "ev_attempt_failed": "{provider} · {model}: failed after {secs} s ({err})",
        "ev_retry_wait": "Waiting {secs} s before trying again…",
        "ev_no_json_mode": "{model} does not support JSON mode; sending again without it",
        "ev_daily_quota": "{provider} · {model}: free quota used up for today, trying the next model",
        "ev_switch": "{provider} is not available ({err}). Switching to Gemini",
        "ev_extracted": "Extracted with {provider} · {model}",
        "ev_saving": "Saving and checking the quotes…",
        "ev_verified": "Quote check: {ok} matched, {fixed} page numbers fixed, {bad} not found",
        "up_header": "### 📤 Upload papers",
        "up_label": "Choose one or more PDF files:",
        "up_detect": "🔎 Detect author & year",
        "up_detecting": "Detecting {name}...",
        "up_review": "Check before saving. You can edit author, year, title or ID.",
        "up_regen": "🔁 Rebuild IDs from author/year",
        "up_save": "💾 Save to library",
        "up_saved": "Saved {n} paper(s).",
        "up_dup_file": "{name}: this file is already in the library ({key}), skipped.",
        "up_dup_key": "ID {key} already exists, changed to {new}.",
        "up_cancel": "Cancel",
        "lib_header": "### 📚 Paper library",
        "lib_empty": "No papers yet. Upload some above.",
        "an_header": "### 🧪 Analyze a paper",
        "an_select": "Choose a paper:",
    },
    "🇹🇼 繁體中文": {
        "up_pick": "🖥️ 從電腦選擇檔案", "up_pick_help": "開啟系統的選擇檔案視窗，App 便能記住原始檔案位置（類似 Zalo）。",
        "up_pick_fail": "無法開啟選擇檔案視窗：{err}",
        "up_browser": "或透過瀏覽器拖放（App 需自行尋找原始檔案）",
        "up_dup_path": "{name}：論文已存在（{key}），已更新原始檔案位置。",
        "tab_analyze": "🧪 分析論文", "col_folder": "資料夾",
        "src_dirs": "📁 用來尋找原始檔案的資料夾（以 ; 分隔）",
        "src_dirs_help": "瀏覽器不會提供檔案位置，因此 App 會在這些資料夾中尋找名稱與內容相同的檔案。",
        "open_tip": "開啟原始檔案所在資料夾", "missing_tip": "電腦中已找不到原始檔案",
        "open_fail": "無法開啟檔案：{err}",
        "pg_prepare": "準備中", "pg_extract": "正在擷取關係",
        "pg_save": "正在儲存結果", "pg_done": "完成",
        "col_journal": "期刊", "col_year": "年份", "col_title": "論文標題",
        "col_authors": "作者", "col_id": "ID", "col_extracted": "已分析",
        "an_pick": "選擇尚未分析的論文：", "an_type": "…或輸入 ID（若有填寫則優先）：",
        "an_all_done": "所有論文皆已分析。如需重新分析請輸入 ID。",
        "an_not_found": "論文庫中找不到 ID {key}。",
        "an_again": "論文 {key} 已於 {when} 分析過，再次分析將覆蓋結果。",
        "an_again_short": "ℹ️ 此論文已於 {when} 分析過（{n} 個關係）。",
        "dlg_title": "重新分析此論文？",
        "dlg_body": "論文 **{key}** 已於 {when} 分析過（{n} 個關係）。重新分析將**取代全部**關係，包括核准標記。",
        "dlg_yes": "🔁 重新分析",
        "dlg_no": "取消",
        "timer": "⏱ 已執行 **{elapsed}**",
        "timer_prev": " · 上次此論文約花了 {prev}",
        "done_total": "🏁 完成，共 **{elapsed}**",
        "ev_prepared": "已讀取 {pages} 頁（已移除參考文獻），約 {tokens:,} 個 token",
        "ev_try": "傳送給 {provider} · {model}（第 {attempt}/{max} 次嘗試）",
        "ev_waiting": "已送出，等待模型閱讀論文…（通常最久的一步）",
        "ev_stream": "模型正在撰寫結果：已收到 {chars:,} 個字元，約 {rels} 個關係…",
        "ev_answer": "{provider} · {model} 於 {secs} 秒後完成：{rels} 個關係",
        "ev_self_check": "自我檢查：修正 {fixed} 個標籤／連結，移除 {dropped} 筆重複列，標記 {flagged} 處待確認（剩 {rels} 個關係）",
        "ev_attempt_failed": "{provider} · {model}：{secs} 秒後失敗（{err}）",
        "ev_retry_wait": "等待 {secs} 秒後重試…",
        "ev_no_json_mode": "{model} 不支援 JSON 模式，改為不使用此模式重新傳送",
        "ev_daily_quota": "{provider} · {model}：今日免費額度已用完，改用下一個模型",
        "ev_switch": "{provider} 無法使用（{err}），改用 Gemini",
        "ev_extracted": "已使用 {provider} · {model} 擷取",
        "ev_saving": "正在儲存並檢查引文…",
        "ev_verified": "引文檢查：{ok} 個相符，{fixed} 個已修正頁碼，{bad} 個找不到",
        "up_header": "### 📤 上傳論文",
        "up_label": "選擇一個或多個 PDF 檔案：",
        "up_detect": "🔎 辨識作者與年份",
        "up_detecting": "正在辨識 {name}...",
        "up_review": "儲存前請檢查，可修改作者、年份、標題或 ID。",
        "up_regen": "🔁 依作者/年份重建 ID",
        "up_save": "💾 存入論文庫",
        "up_saved": "已儲存 {n} 篇論文。",
        "up_dup_file": "{name}：此檔案已在論文庫中（{key}），已略過。",
        "up_dup_key": "ID {key} 已存在，改為 {new}。",
        "up_cancel": "取消",
        "lib_header": "### 📚 論文庫",
        "lib_empty": "尚無論文，請先上傳。",
        "an_header": "### 🧪 分析論文",
        "an_select": "選擇論文：",
    },
}
# ---- strings for the review tab (step 4)
REVIEW_TEXT = {
    "🇻🇳 Tiếng Việt": {
        "tab_review": "✅ Duyệt quan hệ",
        "rev_header": "### ✅ Duyệt quan hệ",
        "rev_intro": "Sửa ô nếu cần, tick **Đã duyệt** cho dòng đúng, rồi bấm **Lưu**. Chỉ dòng đã duyệt mới được dùng để dựng graph (Bước 5).",
        "rev_pick": "Chọn paper:",
        "rev_none": "Chưa có paper nào được phân tích.",
        "rev_empty": "Paper này không có quan hệ nào.",
        "rev_summary": "**{n}** quan hệ · 🟢 {v} khớp · 🔵 {f} đã sửa trang · 🟡 {u} chưa khớp · ✅ {a} đã duyệt",
        "rev_filter": "Hiển thị:",
        "rev_f_all": "Tất cả", "rev_f_unverified": "Chỉ dòng 🟡 chưa khớp", "rev_f_unapproved": "Chỉ dòng chưa duyệt",
        "rev_filtered_empty": "Không có dòng nào theo bộ lọc này.",
        "rev_c_approved": "Đã duyệt", "rev_c_status": "Trích dẫn", "rev_c_row": "#", "rev_c_hyp": "Giả thuyết",
        "rev_c_iv": "Biến độc lập (IV)", "rev_c_iv_m": "Cách đo IV", "rev_c_mod": "Biến điều tiết",
        "rev_c_med": "Biến trung gian", "rev_c_dv": "Biến phụ thuộc (DV)", "rev_c_dv_m": "Cách đo DV",
        "rev_c_role": "Vai trò", "rev_c_form": "Kết quả", "rev_c_type": "Loại quan hệ",
        "rev_c_est": "Phương pháp ước lượng", "rev_c_main": "Chính / Robustness",
        "rev_c_page": "Trang (AI ghi)", "rev_c_found": "Trang tìm thấy", "rev_c_quote": "Câu trích",
        "rev_c_study": "Nghiên cứu (study)", "rev_c_cond": "Điều kiện / nhóm", "rev_c_sample": "Mẫu",
        "rev_c_effect": "Thống kê / effect size",
        "rev_model_header": "#### 🧭 Research model (vẽ từ các dòng đã trích)", "rev_model_only_ok": "Chỉ dòng đã duyệt",
        "rev_model_legend": "Mũi tên xanh = dương · đỏ = âm · xám nét đứt = không có ý nghĩa · cam = kết quả khác nhau giữa các study/nhóm. Nhãn trên mũi tên = giả thuyết trực tiếp. Ô xanh nhạt = mediator (đường gián tiếp chấm mờ, liệt kê bên dưới); ô vàng + nét đứt nâu = moderator (một mũi tên cho mỗi moderator, chi tiết bên dưới). Không gồm dòng robustness.",
        "rev_model_mod_line": "{w} ({labels}) điều tiết {n} đường: {results}",
        "rev_model_moderation": "**Điều tiết (moderation)**",
        "rev_model_indirect": "**Đường gián tiếp (mediation)**",
        "rev_model_compact_help": "Bật: mỗi moderator chỉ một mũi tên. Tắt: vẽ moderator vào từng đường mà nó điều tiết (như hình trong bài, nhưng rối hơn).",
        "rev_model_compact": "Gọn",
        "rev_model_empty": "Chưa có dòng nào để vẽ (hãy bỏ chọn \"Chỉ dòng đã duyệt\" hoặc duyệt vài dòng).",
        "rev_status_help": "🟢 VERIFIED: câu trích khớp đúng trang · 🔵 PAGE_FIXED: khớp ở trang khác · 🟡 UNVERIFIED: không tìm thấy trong paper",
        "rev_save": "💾 Lưu thay đổi",
        "rev_approve_all": "✅ Duyệt tất cả dòng đã khớp",
        "rev_approve_all_help": "Tick duyệt cho mọi dòng 🟢 và 🔵 của paper này. Hãy lưu các ô đã sửa trước.",
        "rev_saved": "Đã lưu {n} dòng; kiểm tra lại câu trích của {m} dòng.",
        "rev_nothing": "Không có thay đổi nào để lưu.",
        "rev_approved_n": "Đã duyệt thêm {n} dòng.",
        "rev_unsaved": "✏️ Có **{n} dòng** đã sửa nhưng chưa lưu. Đổi paper hoặc bộ lọc trước khi lưu sẽ mất các thay đổi này.",
        "rev_view_header": "#### 🔍 Xem câu trích trong trang PDF",
        "rev_view_pick": "Chọn dòng:",
        "rev_view_page": "Trang {p} của PDF (phần tô vàng là đoạn khớp nhất với câu trích)",
        "rev_view_nomatch": "Không tìm được đoạn nào đủ giống câu trích trên trang {p}.",
        "rev_view_nopage": "Không có chữ của trang {p}.",
        "dlg_lost": "⚠️ **{n} dòng đã duyệt** của paper này sẽ bị mất.",
    },
    "🇬🇧 English": {
        "tab_review": "✅ Review Relationships",
        "rev_header": "### ✅ Review Relationships",
        "rev_intro": "Edit cells if needed, tick **Approved** for correct rows, then click **Save**. Only approved rows will be used to build the graph (step 5).",
        "rev_pick": "Choose a paper:",
        "rev_none": "No paper has been analyzed yet.",
        "rev_empty": "This paper has no relationships.",
        "rev_summary": "**{n}** relationships · 🟢 {v} matched · 🔵 {f} page fixed · 🟡 {u} not found · ✅ {a} approved",
        "rev_filter": "Show:",
        "rev_f_all": "All", "rev_f_unverified": "Only 🟡 not found", "rev_f_unapproved": "Only not approved",
        "rev_filtered_empty": "No rows for this filter.",
        "rev_c_approved": "Approved", "rev_c_status": "Quote check", "rev_c_row": "#", "rev_c_hyp": "Hypothesis",
        "rev_c_iv": "Independent variable (IV)", "rev_c_iv_m": "IV measure", "rev_c_mod": "Moderator",
        "rev_c_med": "Mediator", "rev_c_dv": "Dependent variable (DV)", "rev_c_dv_m": "DV measure",
        "rev_c_role": "Role", "rev_c_form": "Result", "rev_c_type": "Relation type",
        "rev_c_est": "Estimator", "rev_c_main": "Main / Robustness",
        "rev_model_mod_line": "{w} ({labels}) moderates {n} paths: {results}",
        "rev_model_moderation": "**Moderation**",
        "rev_model_indirect": "**Indirect paths (mediation)**",
        "rev_model_compact_help": "On: one arrow per moderator. Off: an arrow from the moderator into every path it moderates (like the paper's figure, but busier).",
        "rev_model_compact": "Compact",
        "rev_c_page": "Page (AI)", "rev_c_found": "Page found", "rev_c_quote": "Quote",
        "rev_c_study": "Study", "rev_c_cond": "Conditions / group", "rev_c_sample": "Sample",
        "rev_c_effect": "Statistic / effect size",
        "rev_model_header": "#### 🧭 Research model (drawn from the extracted rows)", "rev_model_only_ok": "Approved rows only",
        "rev_model_legend": "Green arrow = positive · red = negative · grey dashed = not significant · orange = results differ across studies/groups. Labels on arrows = direct hypotheses. Light-blue box = mediator (indirect paths dotted, listed below); yellow box + brown dashed arrow = moderator (one arrow per moderator, details below). Robustness rows are left out.",
        "rev_model_empty": "No row to draw yet (turn off \"Approved rows only\" or approve some rows).",
        "rev_status_help": "🟢 VERIFIED: quote found on its page · 🔵 PAGE_FIXED: found on another page · 🟡 UNVERIFIED: not found in the paper",
        "rev_save": "💾 Save changes",
        "rev_approve_all": "✅ Approve all matched rows",
        "rev_approve_all_help": "Tick every 🟢 and 🔵 row of this paper. Save your edited cells first.",
        "rev_saved": "Saved {n} rows; quote checked again for {m} rows.",
        "rev_nothing": "Nothing to save.",
        "rev_approved_n": "Approved {n} more rows.",
        "rev_unsaved": "✏️ **{n} rows** are edited but not saved. Changing the paper or the filter before saving will lose these edits.",
        "rev_view_header": "#### 🔍 See the quote on its PDF page",
        "rev_view_pick": "Choose a row:",
        "rev_view_page": "PDF page {p} (the yellow part is the closest match to the quote)",
        "rev_view_nomatch": "No part of page {p} is close enough to the quote.",
        "rev_view_nopage": "No text for page {p}.",
        "dlg_lost": "⚠️ **{n} approved rows** of this paper will be lost.",
    },
    "🇹🇼 繁體中文": {
        "tab_review": "✅ 審核關係",
        "rev_header": "### ✅ 審核關係",
        "rev_intro": "需要時可修改儲存格，為正確的列勾選**已核准**，然後按**儲存**。只有已核准的列會用來建立圖譜（第 5 步）。",
        "rev_pick": "選擇論文：",
        "rev_none": "尚未分析任何論文。",
        "rev_empty": "此論文沒有任何關係。",
        "rev_summary": "**{n}** 個關係 · 🟢 {v} 個相符 · 🔵 {f} 個已修正頁碼 · 🟡 {u} 個找不到 · ✅ {a} 個已核准",
        "rev_filter": "顯示：",
        "rev_f_all": "全部", "rev_f_unverified": "只顯示 🟡 找不到", "rev_f_unapproved": "只顯示未核准",
        "rev_filtered_empty": "此篩選條件下沒有資料列。",
        "rev_model_mod_line": "{w}（{labels}）調節 {n} 條路徑：{results}",
        "rev_model_moderation": "**調節**",
        "rev_model_indirect": "**間接路徑（中介）**",
        "rev_model_compact_help": "開啟：每個調節變數只有一個箭頭。關閉：調節變數指向每一條被調節的路徑（如論文圖，但較雜亂）。",
        "rev_model_compact": "精簡",
        "rev_c_approved": "已核准", "rev_c_status": "引文檢查", "rev_c_row": "#", "rev_c_hyp": "假說",
        "rev_c_iv": "自變數 (IV)", "rev_c_iv_m": "IV 測量方式", "rev_c_mod": "調節變數",
        "rev_c_med": "中介變數", "rev_c_dv": "依變數 (DV)", "rev_c_dv_m": "DV 測量方式",
        "rev_c_role": "角色", "rev_c_form": "結果", "rev_c_type": "關係類型",
        "rev_c_est": "估計方法", "rev_c_main": "主要 / 穩健性",
        "rev_c_page": "頁碼（AI）", "rev_c_found": "找到的頁碼", "rev_c_quote": "引文",
        "rev_c_study": "研究（Study）", "rev_c_cond": "實驗條件 / 組別", "rev_c_sample": "樣本",
        "rev_c_effect": "統計量 / 效果量",
        "rev_model_header": "#### 🧭 研究模型（由擷取的關係繪製）", "rev_model_only_ok": "僅已核准的列",
        "rev_model_legend": "綠色箭頭 = 正向 · 紅色 = 負向 · 灰色虛線 = 不顯著 · 橘色 = 各研究/組別結果不同。箭頭上的標籤 = 直接假設。淺藍框 = 中介變數（間接路徑以淡點線表示，列於下方）；黃框 + 棕色虛線 = 調節變數（每個調節變數一個箭頭，詳情見下方）。不含穩健性檢定的列。",
        "rev_model_empty": "尚無可繪製的列（請關閉「僅已核准的列」或先核准幾列）。",
        "rev_status_help": "🟢 VERIFIED：引文在該頁找到 · 🔵 PAGE_FIXED：在其他頁找到 · 🟡 UNVERIFIED：論文中找不到",
        "rev_save": "💾 儲存變更",
        "rev_approve_all": "✅ 核准所有相符的列",
        "rev_approve_all_help": "勾選此論文所有 🟢 和 🔵 的列。請先儲存已修改的儲存格。",
        "rev_saved": "已儲存 {n} 列；重新檢查了 {m} 列的引文。",
        "rev_nothing": "沒有需要儲存的變更。",
        "rev_approved_n": "已再核准 {n} 列。",
        "rev_unsaved": "✏️ 有 **{n} 列**已修改但尚未儲存。儲存前更換論文或篩選條件將會遺失這些修改。",
        "rev_view_header": "#### 🔍 在 PDF 頁面中查看引文",
        "rev_view_pick": "選擇一列：",
        "rev_view_page": "PDF 第 {p} 頁（黃色部分是與引文最接近的段落）",
        "rev_view_nomatch": "第 {p} 頁中沒有與引文足夠相近的段落。",
        "rev_view_nopage": "沒有第 {p} 頁的文字。",
        "dlg_lost": "⚠️ 此論文 **{n} 個已核准的列**將會遺失。",
    },
}

# ---- strings for OpenAlex: sidebar key + "find more papers from a DOI" (step 1b)
OPENALEX_TEXT = {
    "🇻🇳 Tiếng Việt": {
        "msg_go_review": "➡️ Sang tab **✅ Duyệt quan hệ** để kiểm tra và duyệt các quan hệ vừa trích xuất.",
        "sb_header": "### 🔎 Tìm thêm paper từ một DOI",
        "sb_intro": "Nhập DOI của một bài nền (nên là bài tổng quan, xuất bản khoảng 3–4 năm trước). App lấy từ OpenAlex các bài mà bài nền đã trích dẫn (↩ ngược) và các bài trích dẫn lại bài nền (↪ xuôi). Không dùng AI.",
        "sb_need_key": "Cần OpenAlex API key ở thanh bên (miễn phí tại openalex.org/settings/api).",
        "sb_doi": "DOI của bài nền",
        "sb_keywords": "Từ khóa chủ đề (cách nhau bằng dấu phẩy)",
        "sb_keywords_help": "Dùng để chấm điểm sát chủ đề: tìm trong tiêu đề và tóm tắt của từng bài.",
        "sb_back": "↩ Trích dẫn ngược (bài nền đã dẫn)",
        "sb_fwd": "↪ Trích dẫn xuôi (bài dẫn lại bài nền)",
        "sb_max": "Số bài trích dẫn xuôi tối đa",
        "sb_max_help": "Lấy các bài được trích dẫn nhiều nhất trước. Mỗi 100 bài là 1 lượt gọi (0,0001 USD).",
        "sb_run": "🔎 Tìm",
        "sb_bad_doi": "“{doi}” không phải DOI hợp lệ (dạng 10.xxxx/...).",
        "sb_running": "Đang tìm trên OpenAlex…",
        "sb_err_bad_key": "OpenAlex từ chối key (sai key, hoặc key chưa kích hoạt: mở email xác nhận của OpenAlex).",
        "sb_err_budget": "Hết ngân sách OpenAlex hôm nay hoặc gọi quá nhanh. Ngân sách miễn phí làm mới lúc 0h UTC (8h sáng giờ Đài Loan).",
        "sb_err_not_found": "OpenAlex không có bài nào với DOI {doi}.",
        "sb_err_network": "Không kết nối được tới OpenAlex: {err}",
        "sb_err_other": "Lỗi OpenAlex: {err}",
        "sb_seed": "**Bài nền:** {title} ({year}) · {journal} · {cites} trích dẫn",
        "sb_stats": "↩ {refs} tài liệu tham khảo · ↪ {citing} bài trích dẫn lại (đã lấy {fetched}) · {calls} lượt gọi · chi phí ≈ ${cost}",
        "sb_f_dir": "Hướng", "sb_dir_all": "Tất cả", "sb_dir_backward": "↩ Ngược", "sb_dir_forward": "↪ Xuôi",
        "sb_f_year": "Năm xuất bản", "sb_f_min": "Điểm tối thiểu",
        "sb_f_oa": "Chỉ bài có PDF mở", "sb_f_new": "Ẩn bài đã có trong thư viện",
        "sb_shown": "Hiện {n}/{total} bài. Tick cột **Lưu?** rồi bấm nút bên dưới.",
        "sb_score_help": "Điểm 0–100 = 50% sát chủ đề (từ khóa trong tiêu đề + tóm tắt: đủ cả cụm = 1, đủ các từ rời = 0,5) + 30% ảnh hưởng (log số trích dẫn) + 20% độ mới (năm, so trong kết quả). Không nhập từ khóa: 60% ảnh hưởng + 40% độ mới.",
        "sb_c_pick": "Lưu?", "sb_c_score": "Điểm", "sb_c_dir": "Hướng", "sb_c_title": "Tiêu đề", "sb_c_year": "Năm",
        "sb_c_journal": "Tạp chí", "sb_c_cites": "Trích dẫn", "sb_c_type": "Loại", "sb_c_matched": "Từ khóa khớp",
        "sb_c_lib": "Đã có", "sb_c_doi": "DOI", "sb_c_pdf": "PDF mở",
        "sb_save": "💾 Lưu bài đã chọn vào danh sách cần đọc",
        "sb_saved": "Đã thêm {new} bài mới vào danh sách cần đọc (đã chọn {n}).",
        "sb_none_picked": "Chưa chọn bài nào.",
        "tr_header": "### 📋 Danh sách cần đọc",
        "tr_empty": "Chưa có bài nào. Tìm từ một DOI ở trên rồi tick để lưu.",
        "tr_summary": "{n} bài · 📥 {lib} đã nạp vào thư viện · 📄 {pdf} có PDF mở",
        "tr_hint": "Tải PDF (link 📄 hoặc qua thư viện trường), rồi nạp ở phần 📤 phía trên. Bài có cùng DOI sẽ tự chuyển sang 📥.",
        "tr_c_del": "Xóa?", "tr_c_status": "Trạng thái", "tr_c_seed": "Từ bài nền",
        "tr_in_lib": "📥 Đã nạp", "tr_to_read": "📖 Cần đọc",
        "tr_delete": "🗑️ Xóa các bài đã tick", "tr_deleted": "Đã xóa {n} bài khỏi danh sách.",
        "tr_csv": "📥 Tải CSV",
    },
    "🇬🇧 English": {
        "msg_go_review": "➡️ Open the **✅ Review Relationships** tab to check and approve the new relationships.",
        "sb_header": "### 🔎 Find more papers from one DOI",
        "sb_intro": "Enter the DOI of a seed paper (ideally a review published 3–4 years ago). The app gets from OpenAlex the papers the seed cites (↩ backward) and the papers that cite the seed (↪ forward). No AI is used.",
        "sb_need_key": "An OpenAlex API key is needed in the sidebar (free at openalex.org/settings/api).",
        "sb_doi": "DOI of the seed paper",
        "sb_keywords": "Topic keywords (separated by commas)",
        "sb_keywords_help": "Used for the topic score: searched in the title and abstract of each paper.",
        "sb_back": "↩ Backward (papers the seed cites)",
        "sb_fwd": "↪ Forward (papers citing the seed)",
        "sb_max": "Maximum forward papers",
        "sb_max_help": "The most cited papers come first. Every 100 papers is 1 call ($0.0001).",
        "sb_run": "🔎 Search",
        "sb_bad_doi": "“{doi}” is not a valid DOI (format 10.xxxx/...).",
        "sb_running": "Searching OpenAlex…",
        "sb_err_bad_key": "OpenAlex refused the key (wrong key, or not activated yet: open the OpenAlex confirmation email).",
        "sb_err_budget": "The OpenAlex budget for today is used up, or the calls were too fast. The free budget resets at 00:00 UTC (8 am Taiwan time).",
        "sb_err_not_found": "OpenAlex has no paper with DOI {doi}.",
        "sb_err_network": "Could not reach OpenAlex: {err}",
        "sb_err_other": "OpenAlex error: {err}",
        "sb_seed": "**Seed paper:** {title} ({year}) · {journal} · {cites} citations",
        "sb_stats": "↩ {refs} references · ↪ {citing} citing papers ({fetched} fetched) · {calls} calls · cost ≈ ${cost}",
        "sb_f_dir": "Direction", "sb_dir_all": "All", "sb_dir_backward": "↩ Backward", "sb_dir_forward": "↪ Forward",
        "sb_f_year": "Publication year", "sb_f_min": "Minimum score",
        "sb_f_oa": "Only papers with an open PDF", "sb_f_new": "Hide papers already in the library",
        "sb_shown": "Showing {n}/{total} papers. Tick **Save?** and click the button below.",
        "sb_score_help": "Score 0–100 = 50% topic (keywords in title + abstract: whole phrase = 1, all words separately = 0.5) + 30% influence (log of citations) + 20% recency (year, within the results). Without keywords: 60% influence + 40% recency.",
        "sb_c_pick": "Save?", "sb_c_score": "Score", "sb_c_dir": "Direction", "sb_c_title": "Title", "sb_c_year": "Year",
        "sb_c_journal": "Journal", "sb_c_cites": "Citations", "sb_c_type": "Type", "sb_c_matched": "Keywords found",
        "sb_c_lib": "In library", "sb_c_doi": "DOI", "sb_c_pdf": "Open PDF",
        "sb_save": "💾 Save the selected papers to the reading list",
        "sb_saved": "Added {new} new papers to the reading list ({n} selected).",
        "sb_none_picked": "No paper selected.",
        "tr_header": "### 📋 Reading list",
        "tr_empty": "No papers yet. Search from a DOI above and tick papers to save them.",
        "tr_summary": "{n} papers · 📥 {lib} already in the library · 📄 {pdf} with an open PDF",
        "tr_hint": "Download the PDF (📄 link or through your university library), then add it in the 📤 section above. A paper with the same DOI turns into 📥 automatically.",
        "tr_c_del": "Delete?", "tr_c_status": "Status", "tr_c_seed": "From seed",
        "tr_in_lib": "📥 In library", "tr_to_read": "📖 To read",
        "tr_delete": "🗑️ Delete the ticked papers", "tr_deleted": "Deleted {n} papers from the list.",
        "tr_csv": "📥 Download CSV",
    },
    "🇹🇼 繁體中文": {
        "msg_go_review": "➡️ 請前往 **✅ 審核關係** 分頁，檢查並核准剛擷取的關係。",
        "sb_header": "### 🔎 從一個 DOI 找更多論文",
        "sb_intro": "輸入一篇種子論文的 DOI（建議是約 3–4 年前發表的綜述）。程式會從 OpenAlex 取得種子論文引用的論文（↩ 向後）以及引用種子論文的論文（↪ 向前）。不使用 AI。",
        "sb_need_key": "需要在側邊欄輸入 OpenAlex API Key（可在 openalex.org/settings/api 免費取得）。",
        "sb_doi": "種子論文的 DOI",
        "sb_keywords": "主題關鍵字（以逗號分隔）",
        "sb_keywords_help": "用於計算主題相關分數：在每篇論文的標題與摘要中搜尋。",
        "sb_back": "↩ 向後引用（種子論文引用的論文）",
        "sb_fwd": "↪ 向前引用（引用種子論文的論文）",
        "sb_max": "向前引用論文上限",
        "sb_max_help": "先取被引用次數最多的論文。每 100 篇為 1 次呼叫（0.0001 美元）。",
        "sb_run": "🔎 搜尋",
        "sb_bad_doi": "「{doi}」不是有效的 DOI（格式 10.xxxx/...）。",
        "sb_running": "正在搜尋 OpenAlex…",
        "sb_err_bad_key": "OpenAlex 拒絕此 Key（Key 錯誤，或尚未啟用：請開啟 OpenAlex 的確認郵件）。",
        "sb_err_budget": "今日 OpenAlex 額度已用完，或呼叫過快。免費額度於 UTC 0 點（台灣時間上午 8 點）重置。",
        "sb_err_not_found": "OpenAlex 找不到 DOI 為 {doi} 的論文。",
        "sb_err_network": "無法連線至 OpenAlex：{err}",
        "sb_err_other": "OpenAlex 錯誤：{err}",
        "sb_seed": "**種子論文：** {title}（{year}）· {journal} · {cites} 次引用",
        "sb_stats": "↩ {refs} 篇參考文獻 · ↪ {citing} 篇引用論文（已取得 {fetched} 篇）· {calls} 次呼叫 · 費用約 ${cost}",
        "sb_f_dir": "方向", "sb_dir_all": "全部", "sb_dir_backward": "↩ 向後", "sb_dir_forward": "↪ 向前",
        "sb_f_year": "發表年份", "sb_f_min": "最低分數",
        "sb_f_oa": "只顯示有公開 PDF 的論文", "sb_f_new": "隱藏已在論文庫中的論文",
        "sb_shown": "顯示 {n}/{total} 篇。勾選 **儲存？** 後按下方按鈕。",
        "sb_score_help": "分數 0–100 = 50% 主題相關（關鍵字出現在標題 + 摘要：完整詞組 = 1，各詞分別出現 = 0.5）+ 30% 影響力（引用次數取對數）+ 20% 新近程度（年份，在結果中比較）。未輸入關鍵字時：60% 影響力 + 40% 新近程度。",
        "sb_c_pick": "儲存？", "sb_c_score": "分數", "sb_c_dir": "方向", "sb_c_title": "標題", "sb_c_year": "年份",
        "sb_c_journal": "期刊", "sb_c_cites": "引用次數", "sb_c_type": "類型", "sb_c_matched": "符合的關鍵字",
        "sb_c_lib": "已在庫中", "sb_c_doi": "DOI", "sb_c_pdf": "公開 PDF",
        "sb_save": "💾 將選取的論文存入待讀清單",
        "sb_saved": "已將 {new} 篇新論文加入待讀清單（已選 {n} 篇）。",
        "sb_none_picked": "尚未選取任何論文。",
        "tr_header": "### 📋 待讀清單",
        "tr_empty": "尚無論文。請在上方從 DOI 搜尋並勾選儲存。",
        "tr_summary": "{n} 篇 · 📥 {lib} 篇已在論文庫 · 📄 {pdf} 篇有公開 PDF",
        "tr_hint": "下載 PDF（📄 連結或透過學校圖書館），再於上方 📤 區上傳。DOI 相同的論文會自動變成 📥。",
        "tr_c_del": "刪除？", "tr_c_status": "狀態", "tr_c_seed": "來自種子",
        "tr_in_lib": "📥 已在庫中", "tr_to_read": "📖 待讀",
        "tr_delete": "🗑️ 刪除已勾選的論文", "tr_deleted": "已從清單刪除 {n} 篇論文。",
        "tr_csv": "📥 下載 CSV",
    },
}

# ---- strings for the "Find papers" tab and DOI checks at upload
DOI_TEXT = {
    "🇻🇳 Tiếng Việt": {
        "tab_find": "🔎 Tìm tài liệu",
        "up_review": "Kiểm tra lại trước khi lưu. Có thể sửa tác giả, năm, tiêu đề, ID hoặc DOI. **Mỗi paper phải có DOI** (để nối với tab 🔎 Tìm tài liệu).",
        "col_doi_status": "DOI",
        "up_doi_missing": "❌ Thiếu hoặc sai DOI: **{files}**. Dán DOI vào cột DOI (dạng 10.xxxx/...), hoặc bấm “Tìm DOI theo tiêu đề”.",
        "up_doi_dup": "⚠️ DOI đã có trong thư viện hoặc bị trùng trong lô này: **{files}**.",
        "up_save_blocked": "Chỉ lưu được khi mọi dòng có ✅ ở cột DOI.",
        "up_find_doi": "🔎 Tìm DOI theo tiêu đề",
        "up_find_doi_help": "Tra tiêu đề trên Crossref (miễn phí) cho các dòng chưa có DOI. Chỉ tự điền khi tiêu đề tìm được giống từ 90% trở lên.",
        "up_doi_found": "{file}: đã điền DOI {doi}.",
        "up_doi_unsure": "{file}: chưa chắc chắn. Bài gần nhất trên Crossref là “{title}” (giống {sim}%), DOI {doi}. Nếu đúng, hãy dán DOI này vào bảng.",
        "up_doi_none": "{file}: Crossref không tìm thấy bài nào theo tiêu đề này.",
        "up_doi_notitle": "{file}: chưa có tiêu đề để tìm. Hãy nhập tiêu đề hoặc DOI.",
        "sb_from_lib": "Chọn bài nền từ thư viện",
        "sb_from_lib_none": "— Không chọn, tự nhập DOI —",
    },
    "🇬🇧 English": {
        "tab_find": "🔎 Find Papers",
        "up_review": "Check before saving. You can edit author, year, title, ID or DOI. **Every paper needs a DOI** (to link with the 🔎 Find Papers tab).",
        "col_doi_status": "DOI",
        "up_doi_missing": "❌ Missing or invalid DOI: **{files}**. Paste the DOI in the DOI column (format 10.xxxx/...), or click “Find DOI from title”.",
        "up_doi_dup": "⚠️ DOI already in the library or repeated in this batch: **{files}**.",
        "up_save_blocked": "You can save only when every row has ✅ in the DOI column.",
        "up_find_doi": "🔎 Find DOI from title",
        "up_find_doi_help": "Looks up the title on Crossref (free) for rows without a DOI. Fills it in only when the found title is at least 90% similar.",
        "up_doi_found": "{file}: DOI {doi} filled in.",
        "up_doi_unsure": "{file}: not sure. The closest paper on Crossref is “{title}” ({sim}% similar), DOI {doi}. If it is right, paste this DOI into the table.",
        "up_doi_none": "{file}: Crossref found no paper for this title.",
        "up_doi_notitle": "{file}: no title to search with. Please enter the title or the DOI.",
        "sb_from_lib": "Choose the seed paper from the library",
        "sb_from_lib_none": "— None, type a DOI —",
    },
    "🇹🇼 繁體中文": {
        "tab_find": "🔎 尋找文獻",
        "up_review": "儲存前請檢查，可修改作者、年份、標題、ID 或 DOI。**每篇論文都必須有 DOI**（以便與 🔎 尋找文獻 分頁連結）。",
        "col_doi_status": "DOI",
        "up_doi_missing": "❌ 缺少或無效的 DOI：**{files}**。請在 DOI 欄貼上 DOI（格式 10.xxxx/...），或按「依標題尋找 DOI」。",
        "up_doi_dup": "⚠️ DOI 已在論文庫中，或在此批次中重複：**{files}**。",
        "up_save_blocked": "所有列的 DOI 欄都顯示 ✅ 時才能儲存。",
        "up_find_doi": "🔎 依標題尋找 DOI",
        "up_find_doi_help": "為沒有 DOI 的列在 Crossref（免費）上查詢標題。只有找到的標題相似度達 90% 以上時才會自動填入。",
        "up_doi_found": "{file}：已填入 DOI {doi}。",
        "up_doi_unsure": "{file}：無法確定。Crossref 上最接近的論文是「{title}」（相似度 {sim}%），DOI {doi}。若正確，請將此 DOI 貼到表格中。",
        "up_doi_none": "{file}：Crossref 找不到符合此標題的論文。",
        "up_doi_notitle": "{file}：沒有可搜尋的標題。請輸入標題或 DOI。",
        "sb_from_lib": "從論文庫選擇種子論文",
        "sb_from_lib_none": "— 不選，自行輸入 DOI —",
    },
}

# ---- strings for editing / deleting a paper in the library
EDIT_TEXT = {
    "🇻🇳 Tiếng Việt": {
        "lib_actions": "Sửa / Xóa",
        "tip_edit": "Sửa thông tin hoặc đổi ID", "tip_delete": "Xóa paper này",
        "ed_title": "### ✏️ Sửa thông tin paper",
        "ed_id": "ID", "ed_title_f": "Tiêu đề", "ed_authors": "Tác giả", "ed_year": "Năm",
        "ed_journal": "Tạp chí", "ed_doi": "DOI",
        "ed_save": "💾 Lưu", "ed_cancel": "Hủy",
        "ed_bad_doi": "DOI không hợp lệ (dạng 10.xxxx/...).",
        "ed_doi_taken": "DOI này đã thuộc về paper {key}.",
        "ed_bad_id": "ID chỉ gồm chữ cái không dấu, số, dấu _ hoặc - (tối đa 80 ký tự).",
        "ed_id_taken": "ID {key} đã có.",
        "ed_id_note": "Đổi ID sẽ đổi theo ở mọi nơi: các trang, các quan hệ (giữ dấu duyệt) và tên file PDF.",
        "ed_gold_warn": "⚠️ Paper này có đáp án mẫu `eval/gold/{key}.json`. Nếu đổi ID, harness sẽ không còn khớp (phải đổi tên file đáp án theo).",
        "ed_saved": "Đã lưu thay đổi cho {key}.",
        "ed_renamed": "Đã đổi ID {old} → {new} (kèm {pages} trang, {rels} quan hệ và file PDF).",
        "del_title": "### 🗑️ Xóa paper?",
        "del_body": "Xóa **{key}** sẽ xóa {pages} trang, {rels} quan hệ (trong đó {appr} dòng đã duyệt) khỏi cơ sở dữ liệu. File PDF được chuyển vào `data/deleted/` để có thể lấy lại.",
        "del_cascade": "Cùng lúc sẽ dọn **{vars}** biến, **{cons}** khái niệm và **{fams}** nhóm lớn không còn paper nào dùng (trước khi xóa, một bản sao database được lưu vào `data/backups/`).",
        "del_yes": "🗑️ Xóa", "del_no": "Hủy",
        "del_done": "Đã xóa {key}. File PDF được chuyển tới {path}.",
        "del_done_nopdf": "Đã xóa {key}.",
    },
    "🇬🇧 English": {
        "lib_actions": "Edit / Delete",
        "tip_edit": "Edit the details or change the ID", "tip_delete": "Delete this paper",
        "ed_title": "### ✏️ Edit paper details",
        "ed_id": "ID", "ed_title_f": "Title", "ed_authors": "Authors", "ed_year": "Year",
        "ed_journal": "Journal", "ed_doi": "DOI",
        "ed_save": "💾 Save", "ed_cancel": "Cancel",
        "ed_bad_doi": "Invalid DOI (format 10.xxxx/...).",
        "ed_doi_taken": "This DOI already belongs to paper {key}.",
        "ed_bad_id": "The ID may only use letters without accents, digits, _ or - (80 characters at most).",
        "ed_id_taken": "The ID {key} already exists.",
        "ed_id_note": "Changing the ID changes it everywhere: pages, relationships (approvals kept) and the PDF file name.",
        "ed_gold_warn": "⚠️ This paper has an answer key `eval/gold/{key}.json`. If you change the ID, the harness will no longer match (rename the answer key file too).",
        "ed_saved": "Changes saved for {key}.",
        "ed_renamed": "ID changed {old} → {new} (with {pages} pages, {rels} relationships and the PDF file).",
        "del_title": "### 🗑️ Delete this paper?",
        "del_body": "Deleting **{key}** removes {pages} pages and {rels} relationships ({appr} of them approved) from the database. The PDF file is moved to `data/deleted/` so it can be recovered.",
        "del_cascade": "It also cleans up **{vars}** variables, **{cons}** constructs and **{fams}** families that no paper uses any more (a copy of the database is saved to `data/backups/` first).",
        "del_yes": "🗑️ Delete", "del_no": "Cancel",
        "del_done": "Deleted {key}. The PDF file was moved to {path}.",
        "del_done_nopdf": "Deleted {key}.",
    },
    "🇹🇼 繁體中文": {
        "lib_actions": "編輯 / 刪除",
        "tip_edit": "編輯資料或更改 ID", "tip_delete": "刪除此論文",
        "ed_title": "### ✏️ 編輯論文資料",
        "ed_id": "ID", "ed_title_f": "標題", "ed_authors": "作者", "ed_year": "年份",
        "ed_journal": "期刊", "ed_doi": "DOI",
        "ed_save": "💾 儲存", "ed_cancel": "取消",
        "ed_bad_doi": "無效的 DOI（格式 10.xxxx/...）。",
        "ed_doi_taken": "此 DOI 已屬於論文 {key}。",
        "ed_bad_id": "ID 只能使用無重音字母、數字、_ 或 -（最多 80 個字元）。",
        "ed_id_taken": "ID {key} 已存在。",
        "ed_id_note": "更改 ID 會同步更改所有地方：頁面、關係（保留核准標記）和 PDF 檔名。",
        "ed_gold_warn": "⚠️ 此論文有標準答案 `eval/gold/{key}.json`。若更改 ID，評估工具將無法對應（需同時更改答案檔名）。",
        "ed_saved": "已儲存 {key} 的變更。",
        "ed_renamed": "ID 已更改 {old} → {new}（含 {pages} 頁、{rels} 個關係和 PDF 檔）。",
        "del_title": "### 🗑️ 刪除此論文？",
        "del_body": "刪除 **{key}** 將從資料庫移除 {pages} 頁和 {rels} 個關係（其中 {appr} 個已核准）。PDF 檔會移到 `data/deleted/`，之後仍可找回。",
        "del_cascade": "同時會清除 **{vars}** 個變數、**{cons}** 個概念與 **{fams}** 個概念家族，因為已無任何論文使用（刪除前會先將資料庫備份到 `data/backups/`）。",
        "del_yes": "🗑️ 刪除", "del_no": "取消",
        "del_done": "已刪除 {key}。PDF 檔已移到 {path}。",
        "del_done_nopdf": "已刪除 {key}。",
    },
}

# ---- strings for the normalization tab (step 3, v2)
NORM_TEXT = {
    "🇻🇳 Tiếng Việt": {
        "nm_header": "### 🔀 Chuẩn hóa biến",
        "nm_intro": "Gán mỗi biến trong các quan hệ **đã duyệt** vào một **khái niệm chuẩn** để Bước 5 đếm được X → Y trên nhiều paper. Cùng tên nhưng khác cách đo là hai dòng riêng. **Polarity** −1 nghĩa là biến tăng thì khái niệm giảm (ví dụ thời gian lấy hàng → Service Efficiency).",
        "nm_no_approved": "Chưa có quan hệ nào được duyệt. Hãy duyệt ở tab ✅ Duyệt quan hệ trước.",
        "nm_summary": "**{n}** biến từ {r} quan hệ đã duyệt · ✅ {c} đã xác nhận · 💡 {s} có gợi ý · ⚪ {w} chưa có gợi ý",
        "nm_suggest": "💡 Gợi ý khái niệm cho {n} biến mới (gọi AI)",
        "nm_suggest_help": "Chỉ gửi các biến chưa có gợi ý, kèm từ điển hiện có. Dùng model OpenRouter/Gemini ở thanh bên.",
        "nm_need_key": "Cần OpenRouter hoặc Gemini key ở thanh bên để gọi AI. Bạn vẫn có thể tự gõ khái niệm vào bảng.",
        "nm_running": "AI đang gợi ý khái niệm…",
        "nm_suggested": "Đã có gợi ý cho {n}/{total} biến ({used}).",
        "nm_failed": "Không gọi được AI: {err}",
        "nm_filter": "Hiển thị:", "nm_f_all": "Tất cả", "nm_f_todo": "Chưa xác nhận",
        "nm_c_ok": "Xác nhận", "nm_c_status": "Trạng thái", "nm_c_raw": "Biến gốc", "nm_c_measure": "Cách đo",
        "nm_c_roles": "Vai trò", "nm_c_papers": "Paper", "nm_c_n": "Số quan hệ", "nm_c_construct": "Khái niệm chuẩn",
        "nm_c_polarity": "Polarity", "nm_c_example": "Câu trích ví dụ",
        "nm_status_help": "✅ đã xác nhận · 💡 AI gợi ý, chưa xác nhận · ⚪ chưa có gợi ý",
        "nm_save": "💾 Lưu",
        "nm_confirm_all": "✅ Xác nhận tất cả gợi ý đang hiện",
        "nm_saved": "Đã lưu {n} biến.",
        "nm_nothing": "Không có thay đổi nào để lưu.",
        "nm_need_construct": "Bỏ qua {n} dòng được tick xác nhận nhưng chưa có khái niệm.",
        "nm_unsaved": "✏️ Có **{n} dòng** đã sửa nhưng chưa lưu.",
        "nm_dict_header": "#### 📖 Từ điển khái niệm",
        "nm_dict_intro": "Sửa tên để đổi tên khái niệm. Muốn gộp hai khái niệm, dùng tab **Gộp trùng & Từ điển** (có hỏi chiều đo trước khi gộp).",
        "nm_dict_empty": "Từ điển còn trống. Khái niệm được thêm vào khi bạn xác nhận biến.",
        "nm_d_name": "Khái niệm", "nm_d_def": "Định nghĩa", "nm_d_n": "Số biến",
        "nm_dict_save": "💾 Lưu từ điển",
        "nm_dict_saved": "Đã lưu từ điển: {renamed} đổi tên, {merged} gộp, {defs} định nghĩa.",
        "nm_export": "📥 Xuất Excel (biến + từ điển)",
        "msg_busy_norm": "⏳ AI đang gợi ý khái niệm cho các biến. Các nút tạm khóa cho tới khi xong.",
        "msg_busy_fam": "⏳ AI đang gom khái niệm thành nhóm. Các nút tạm khóa cho tới khi xong.",
        "ev_norm_batch": "Lô {lot}/{lots}: gửi {n} biến cho AI",
        "ev_fam_batch": "Lô {lot}/{lots}: gửi {n} khái niệm cho AI",
        "ev_llm_try": "Gửi cho {provider} · {model} (lần thử {attempt})",
        "ev_llm_switch": "{provider} không dùng được ({err})",
        "ev_norm_saving": "Đang lưu gợi ý vào cơ sở dữ liệu…",
        "nm_pg": "AI đang làm lô {lot}/{lots}",
        "nm_pg_prepare": "Đang chuẩn bị…",
        "nm_stopped": "Luồng gọi AI dừng bất ngờ.",
        "fm_header": "### 🧩 Nhóm khái niệm (cấp cao hơn)",
        "fm_intro": "Gom các khái niệm gần nhau thành **nhóm** (higher-order construct), để bản đồ khoảng trống có thể xem ở cấp gọn hơn. **Gộp vào** = khái niệm này đồng nghĩa với một khái niệm khác (cùng chiều): khi xác nhận, các biến của nó chuyển sang khái niệm kia. **Polarity với nhóm** −1 nghĩa là khái niệm tăng thì nhóm giảm (ví dụ Picking Time → Work Efficiency). AI chỉ gợi ý; chỉ dòng bạn tick mới được dùng.",
        "fm_empty": "Từ điển còn trống. Hãy xác nhận khái niệm cho các biến ở bảng trên trước.",
        "fm_summary": "**{n}** khái niệm · ✅ {c} đã xác nhận nhóm · 💡 {s} có gợi ý · ⚪ {w} chưa có · **{f}** nhóm đang dùng",
        "fm_suggest": "🤖 Gợi ý nhóm + khái niệm trùng cho {n} khái niệm chưa xác nhận (gọi AI)",
        "fm_suggest_help": "Gửi các khái niệm chưa xác nhận nhóm (kèm định nghĩa, biến ví dụ, danh sách nhóm đã có) trong một lần gọi cho mỗi 80 khái niệm.",
        "fm_running": "AI đang gom khái niệm thành nhóm…",
        "fm_suggested": "AI đã gợi ý cho {n}/{total} khái niệm ({merges} gợi ý gộp) · {used}. Kiểm tra rồi tick để xác nhận.",
        "fm_failed": "Không gọi được AI: {err}",
        "fm_filter": "Hiển thị",
        "fm_f_all": "Tất cả",
        "fm_f_todo": "Chưa xác nhận",
        "fm_c_ok": "✔ Xác nhận",
        "fm_c_status": "Trạng thái",
        "fm_c_name": "Khái niệm",
        "fm_c_n": "Số biến",
        "fm_c_examples": "Biến ví dụ",
        "fm_c_merge": "Gộp vào (đồng nghĩa)",
        "fm_c_family": "Nhóm",
        "fm_c_polarity": "Polarity với nhóm",
        "fm_c_def": "Định nghĩa khái niệm",
        "fm_status_help": "✅ đã xác nhận · 💡 AI/bạn đã gợi ý, chưa xác nhận · ⚪ chưa có",
        "fm_unsaved": "Có {n} dòng đã sửa nhưng chưa lưu.",
        "fm_save": "💾 Lưu bảng nhóm",
        "fm_confirm_all": "✅ Xác nhận mọi gợi ý đang hiện",
        "fm_nothing": "Không có thay đổi nào để lưu.",
        "fm_saved": "Đã lưu: {fam} khái niệm có nhóm, {merged} khái niệm được gộp.",
        "fm_need_family": "{n} dòng được tick nhưng chưa có nhóm (và không gộp), nên chưa lưu.",
        "fm_fam_header": "**Danh sách nhóm** (sửa tên để đổi tên; gõ trùng tên nhóm khác để gộp hai nhóm)",
        "fm_d_name": "Nhóm",
        "fm_d_def": "Định nghĩa",
        "fm_d_n": "Số khái niệm",
        "fm_d_members": "Các khái niệm",
        "fm_fam_save": "💾 Lưu danh sách nhóm",
        "fm_fam_saved": "Đã lưu danh sách nhóm: {renamed} đổi tên, {merged} gộp, {defs} định nghĩa.",
    },
    "🇬🇧 English": {
        "nm_header": "### 🔀 Normalize Variables",
        "nm_intro": "Map each variable of the **approved** relationships to a **standard construct**, so step 5 can count X → Y across papers. The same name with a different measure stays a separate row. **Polarity** −1 means more of the variable is less of the construct (e.g. picking time → Service Efficiency).",
        "nm_no_approved": "No approved relationships yet. Approve some in the ✅ Review Relationships tab first.",
        "nm_summary": "**{n}** variables from {r} approved relationships · ✅ {c} confirmed · 💡 {s} suggested · ⚪ {w} without suggestion",
        "nm_suggest": "💡 Suggest constructs for {n} new variables (AI)",
        "nm_suggest_help": "Sends only the variables without a suggestion, with the current dictionary. Uses the OpenRouter/Gemini models in the sidebar.",
        "nm_need_key": "An OpenRouter or Gemini key is needed in the sidebar to call the AI. You can still type constructs in the table yourself.",
        "nm_running": "The AI is suggesting constructs…",
        "nm_suggested": "Suggestions for {n}/{total} variables ({used}).",
        "nm_failed": "Could not reach the AI: {err}",
        "nm_filter": "Show:", "nm_f_all": "All", "nm_f_todo": "Not confirmed",
        "nm_c_ok": "Confirm", "nm_c_status": "Status", "nm_c_raw": "Raw variable", "nm_c_measure": "Measure",
        "nm_c_roles": "Role", "nm_c_papers": "Papers", "nm_c_n": "Relationships", "nm_c_construct": "Standard construct",
        "nm_c_polarity": "Polarity", "nm_c_example": "Example quote",
        "nm_status_help": "✅ confirmed · 💡 suggested by AI, not confirmed · ⚪ no suggestion yet",
        "nm_save": "💾 Save",
        "nm_confirm_all": "✅ Confirm all suggestions shown",
        "nm_saved": "Saved {n} variables.",
        "nm_nothing": "Nothing to save.",
        "nm_need_construct": "Skipped {n} rows ticked as confirmed but without a construct.",
        "nm_unsaved": "✏️ **{n} rows** are edited but not saved.",
        "nm_dict_header": "#### 📖 Construct dictionary",
        "nm_dict_intro": "Edit a name to rename the construct. To merge two constructs, use the **Merge & terms** tab (it asks about the direction first).",
        "nm_dict_empty": "The dictionary is empty. Constructs are added when you confirm variables.",
        "nm_d_name": "Construct", "nm_d_def": "Definition", "nm_d_n": "Variables",
        "nm_dict_save": "💾 Save dictionary",
        "nm_dict_saved": "Dictionary saved: {renamed} renamed, {merged} merged, {defs} definitions.",
        "nm_export": "📥 Export Excel (variables + dictionary)",
        "msg_busy_norm": "⏳ The AI is suggesting constructs for the variables. Buttons are locked until it finishes.",
        "msg_busy_fam": "⏳ The AI is grouping constructs into families. Buttons are locked until it finishes.",
        "ev_norm_batch": "Batch {lot}/{lots}: sending {n} variables to the AI",
        "ev_fam_batch": "Batch {lot}/{lots}: sending {n} constructs to the AI",
        "ev_llm_try": "Sending to {provider} · {model} (attempt {attempt})",
        "ev_llm_switch": "{provider} is not available ({err})",
        "ev_norm_saving": "Saving the suggestions to the database…",
        "nm_pg": "The AI is working on batch {lot}/{lots}",
        "nm_pg_prepare": "Preparing…",
        "nm_stopped": "The AI job stopped unexpectedly.",
        "fm_header": "### 🧩 Construct families (higher level)",
        "fm_intro": "Group related constructs into **families** (higher-order constructs), so the gap map can be read at a more compact level. **Merge into** = this construct is a synonym of another one (same direction): when confirmed, its variables move to that construct. **Polarity to family** −1 means more of the construct is less of the family (e.g. Picking Time → Work Efficiency). The AI only suggests; only ticked rows are used.",
        "fm_empty": "The dictionary is empty. Confirm constructs for the variables in the table above first.",
        "fm_summary": "**{n}** constructs · ✅ {c} family confirmed · 💡 {s} suggested · ⚪ {w} none · **{f}** families in use",
        "fm_suggest": "🤖 Suggest families + duplicates for {n} unconfirmed constructs (calls the AI)",
        "fm_suggest_help": "Sends the constructs without a confirmed family (with definitions, example variables and the existing families), one call per 80 constructs.",
        "fm_running": "The AI is grouping constructs into families…",
        "fm_suggested": "The AI suggested {n}/{total} constructs ({merges} merge suggestions) · {used}. Check them, then tick to confirm.",
        "fm_failed": "Could not reach the AI: {err}",
        "fm_filter": "Show",
        "fm_f_all": "All",
        "fm_f_todo": "Not confirmed",
        "fm_c_ok": "✔ Confirm",
        "fm_c_status": "Status",
        "fm_c_name": "Construct",
        "fm_c_n": "Variables",
        "fm_c_examples": "Example variables",
        "fm_c_merge": "Merge into (synonym)",
        "fm_c_family": "Family",
        "fm_c_polarity": "Polarity to family",
        "fm_c_def": "Construct definition",
        "fm_status_help": "✅ confirmed · 💡 suggested by the AI or you, not confirmed · ⚪ none",
        "fm_unsaved": "{n} edited rows are not saved yet.",
        "fm_save": "💾 Save family table",
        "fm_confirm_all": "✅ Confirm all shown suggestions",
        "fm_nothing": "Nothing to save.",
        "fm_saved": "Saved: {fam} constructs with a family, {merged} constructs merged.",
        "fm_need_family": "{n} ticked rows have no family (and no merge), so they were not saved.",
        "fm_fam_header": "**Families** (edit a name to rename it; type the name of another family to merge the two)",
        "fm_d_name": "Family",
        "fm_d_def": "Definition",
        "fm_d_n": "Constructs",
        "fm_d_members": "Members",
        "fm_fam_save": "💾 Save families",
        "fm_fam_saved": "Families saved: {renamed} renamed, {merged} merged, {defs} definitions.",
    },
    "🇹🇼 繁體中文": {
        "nm_header": "### 🔀 變數標準化",
        "nm_intro": "將**已核准**關係中的每個變數對應到一個**標準概念**，讓第 5 步能跨論文統計 X → Y。名稱相同但測量方式不同者分列兩行。**Polarity** −1 表示變數越大、概念越小（例如揀貨時間 → Service Efficiency）。",
        "nm_no_approved": "尚無已核准的關係。請先在 ✅ 審核關係 分頁核准。",
        "nm_summary": "來自 {r} 個已核准關係的 **{n}** 個變數 · ✅ {c} 個已確認 · 💡 {s} 個有建議 · ⚪ {w} 個尚無建議",
        "nm_suggest": "💡 為 {n} 個新變數建議概念（呼叫 AI）",
        "nm_suggest_help": "只傳送尚無建議的變數，並附上目前的詞典。使用側邊欄的 OpenRouter/Gemini 模型。",
        "nm_need_key": "需要在側邊欄設定 OpenRouter 或 Gemini Key 才能呼叫 AI。您仍可自行在表格中輸入概念。",
        "nm_running": "AI 正在建議概念…",
        "nm_suggested": "已為 {n}/{total} 個變數提供建議（{used}）。",
        "nm_failed": "無法呼叫 AI：{err}",
        "nm_filter": "顯示：", "nm_f_all": "全部", "nm_f_todo": "未確認",
        "nm_c_ok": "確認", "nm_c_status": "狀態", "nm_c_raw": "原始變數", "nm_c_measure": "測量方式",
        "nm_c_roles": "角色", "nm_c_papers": "論文", "nm_c_n": "關係數", "nm_c_construct": "標準概念",
        "nm_c_polarity": "Polarity", "nm_c_example": "引文範例",
        "nm_status_help": "✅ 已確認 · 💡 AI 建議、尚未確認 · ⚪ 尚無建議",
        "nm_save": "💾 儲存",
        "nm_confirm_all": "✅ 確認目前顯示的所有建議",
        "nm_saved": "已儲存 {n} 個變數。",
        "nm_nothing": "沒有需要儲存的變更。",
        "nm_need_construct": "已略過 {n} 列：勾選確認但尚未填概念。",
        "nm_unsaved": "✏️ 有 **{n} 列**已修改但尚未儲存。",
        "nm_dict_header": "#### 📖 概念詞典",
        "nm_dict_intro": "編輯名稱即可重新命名概念。若要合併兩個概念，請使用「**合併與詞典**」分頁（合併前會先確認方向）。",
        "nm_dict_empty": "詞典尚為空。確認變數時會自動加入概念。",
        "nm_d_name": "概念", "nm_d_def": "定義", "nm_d_n": "變數數",
        "nm_dict_save": "💾 儲存詞典",
        "nm_dict_saved": "詞典已儲存：{renamed} 個重新命名、{merged} 個合併、{defs} 個定義。",
        "nm_export": "📥 匯出 Excel（變數 + 詞典）",
        "msg_busy_norm": "⏳ AI 正在為變數建議概念，完成前按鈕暫時鎖定。",
        "msg_busy_fam": "⏳ AI 正在將概念歸入群組，完成前按鈕暫時鎖定。",
        "ev_norm_batch": "第 {lot}/{lots} 批：傳送 {n} 個變數給 AI",
        "ev_fam_batch": "第 {lot}/{lots} 批：傳送 {n} 個概念給 AI",
        "ev_llm_try": "傳送給 {provider} · {model}（第 {attempt} 次嘗試）",
        "ev_llm_switch": "{provider} 無法使用（{err}）",
        "ev_norm_saving": "正在將建議存入資料庫…",
        "nm_pg": "AI 正在處理第 {lot}/{lots} 批",
        "nm_pg_prepare": "準備中…",
        "nm_stopped": "AI 工作意外停止。",
        "fm_header": "### 🧩 概念群組（更高層級）",
        "fm_intro": "將相近的概念歸入**群組**（高階構念），讓缺口地圖可以用更精簡的層級檢視。**合併至**＝此概念與另一個概念同義（方向相同）：確認後，其變數會移到該概念。**對群組的 polarity** −1 表示概念越多、群組越少（例如 Picking Time → Work Efficiency）。AI 只提供建議；只有勾選的列才會被採用。",
        "fm_empty": "詞典仍是空的。請先在上方表格確認變數的概念。",
        "fm_summary": "**{n}** 個概念 · ✅ {c} 個已確認群組 · 💡 {s} 個有建議 · ⚪ {w} 個尚無 · 使用中 **{f}** 個群組",
        "fm_suggest": "🤖 為 {n} 個未確認的概念建議群組與重複項（呼叫 AI）",
        "fm_suggest_help": "傳送尚未確認群組的概念（含定義、範例變數與現有群組），每 80 個概念呼叫一次。",
        "fm_running": "AI 正在將概念歸入群組…",
        "fm_suggested": "AI 已為 {n}/{total} 個概念提供建議（{merges} 個合併建議）· {used}。請檢查後勾選確認。",
        "fm_failed": "無法連上 AI：{err}",
        "fm_filter": "顯示",
        "fm_f_all": "全部",
        "fm_f_todo": "尚未確認",
        "fm_c_ok": "✔ 確認",
        "fm_c_status": "狀態",
        "fm_c_name": "概念",
        "fm_c_n": "變數數",
        "fm_c_examples": "範例變數",
        "fm_c_merge": "合併至（同義）",
        "fm_c_family": "群組",
        "fm_c_polarity": "對群組的 polarity",
        "fm_c_def": "概念定義",
        "fm_status_help": "✅ 已確認 · 💡 AI 或您提出的建議，尚未確認 · ⚪ 尚無",
        "fm_unsaved": "有 {n} 列已修改但尚未儲存。",
        "fm_save": "💾 儲存群組表",
        "fm_confirm_all": "✅ 確認目前顯示的所有建議",
        "fm_nothing": "沒有可儲存的變更。",
        "fm_saved": "已儲存：{fam} 個概念有群組，{merged} 個概念已合併。",
        "fm_need_family": "{n} 列已勾選但沒有群組（也未合併），因此未儲存。",
        "fm_fam_header": "**群組清單**（修改名稱即可重新命名；輸入另一個群組的名稱即可合併兩者）",
        "fm_d_name": "群組",
        "fm_d_def": "定義",
        "fm_d_n": "概念數",
        "fm_d_members": "成員概念",
        "fm_fam_save": "💾 儲存群組清單",
        "fm_fam_saved": "群組清單已儲存：{renamed} 個重新命名、{merged} 個合併、{defs} 個定義。",
    },
}

# ---- strings for the knowledge graph tab (step 5)
GRAPH_TEXT = {
    "🇻🇳 Tiếng Việt": {
        "gm_header": "### 🗺️ Bản đồ khoảng trống",
        "gm_intro": "Hàng là khái niệm độc lập (X), cột là khái niệm phụ thuộc (Y). Mỗi ô đếm số lần cặp X → Y được kiểm định trong các quan hệ **đã duyệt** có biến **đã xác nhận** khái niệm. Dấu đã được chỉnh theo polarity. Ô trống là **gap tiềm năng**, chưa chắc là gap thật: hai khái niệm có thể không liên quan.",
        "gm_missing_lib": "Thiếu thư viện để vẽ bản đồ: {err}. Chạy `pip install networkx plotly` trong .venv rồi tải lại trang.",
        "gm_no_tests": "Chưa có kiểm định nào để vẽ. Cần: quan hệ đã duyệt (tab ✅ Duyệt) và biến IV, DV đã xác nhận khái niệm (tab 🔀 Chuẩn hóa).",
        "gm_summary": "**{tests}** kiểm định · **{pairs}** cặp X → Y · **{nodes}** khái niệm · {gaps} ô trống · {skipped} quan hệ đã duyệt bị bỏ qua",
        "gm_skipped": "Xem {n} quan hệ bị bỏ qua (biến chưa xác nhận khái niệm)",
        "gm_reason_iv": "IV chưa xác nhận", "gm_reason_dv": "DV chưa xác nhận", "gm_reason_both": "IV và DV chưa xác nhận",
        "gm_f_years": "Năm xuất bản", "gm_f_main": "Chỉ kết quả chính (main)", "gm_f_est": "Phương pháp ước lượng",
        "gm_f_type": "Loại quan hệ", "gm_f_all": "Tất cả",
        "gm_after_filter": "Sau khi lọc: {tests} kiểm định, {pairs} cặp.",
        "gm_l_positive": "+ Dương", "gm_l_negative": "− Âm", "gm_l_mixed": "⚡ Trái ngược",
        "gm_l_ns": "○ Không có ý nghĩa", "gm_l_nonlinear": "∿ Phi tuyến", "gm_l_empty": "Chưa kiểm định (gap tiềm năng)",
        "gm_axis_x": "Khái niệm phụ thuộc (Y)", "gm_axis_y": "Khái niệm độc lập (X)",
        "gm_hover_tests": "{n} kiểm định: +{pos} · −{neg} · ○{ns} · ∿{nl}",
        "gm_hover_papers": "Paper: {p}", "gm_hover_mods": "Biến điều tiết đã thử: {m}",
        "gm_hover_empty": "Chưa có kiểm định nào → gap tiềm năng",
        "gm_click_hint": "Bấm vào một ô để xem chi tiết, hoặc chọn cặp ở ô bên dưới.",
        "gm_pick": "Cặp X → Y", "gm_pick_none": "— Chọn một cặp —",
        "gm_pair_header": "#### {x} → {y}",
        "gm_pair_counts": "{n} kiểm định (dương {pos}, âm {neg}, không ý nghĩa {ns}, phi tuyến {nl}) từ {papers} paper.",
        "gm_pair_mods": "Biến điều tiết đã được kiểm định trên cặp này: {m}",
        "gm_pair_empty": "Cặp này **chưa có kiểm định nào** trong dữ liệu đã duyệt: đây là một gap tiềm năng. Bước 6 (agent) sẽ đánh giá xem có đáng nghiên cứu không.",
        "gm_c_paper": "Paper", "gm_c_year": "Năm", "gm_c_raw": "Quan hệ gốc", "gm_c_sign": "Dấu (đã chỉnh)",
        "gm_c_flip": "Đảo dấu?", "gm_c_role": "Vai trò", "gm_c_est": "Phương pháp", "gm_c_main": "Main/Robust",
        "gm_c_page": "Trang", "gm_c_quote": "Câu trích", "gm_c_check": "Trích dẫn",
        "gm_flip_yes": "có (polarity)",
        "gm_net_header": "### 🕸️ Sơ đồ mạng khái niệm",
        "gm_net_hover": "{n}: {d} liên kết",
        "gm_json": "📥 Tải graph (JSON)",
        "gm_level": "Cấp hiển thị",
        "gm_level_construct": "Khái niệm",
        "gm_level_family": "Nhóm khái niệm",
        "gm_no_families": "Chưa có nhóm nào được xác nhận. Hãy gom nhóm ở tab 🔀 Chuẩn hóa (phần 🧩 Nhóm khái niệm). Tạm thời bản đồ hiện ở cấp khái niệm.",
        "gm_no_family_note": "{n} khái niệm chưa có nhóm nên hiện bằng chính tên của nó: {names}",
        "gm_summary_family": "**{tests}** kiểm định · **{pairs}** cặp X → Y · **{nodes}** nhóm · {gaps} ô trống · {skipped} quan hệ đã duyệt bị bỏ qua",
        "gm_c_constructs": "Khái niệm (X → Y)",
    },
    "🇬🇧 English": {
        "gm_header": "### 🗺️ Gap Map",
        "gm_intro": "Rows are independent constructs (X), columns are dependent constructs (Y). Each cell counts how often X → Y was tested in **approved** relationships whose variables have a **confirmed** construct. Signs are adjusted by polarity. An empty cell is a **possible gap**, not a sure one: the two constructs may simply be unrelated.",
        "gm_missing_lib": "A library needed for the map is missing: {err}. Run `pip install networkx plotly` in .venv and reload the page.",
        "gm_no_tests": "Nothing to draw yet. Needed: approved relationships (✅ Review tab) and IV, DV variables with a confirmed construct (🔀 Normalize tab).",
        "gm_summary": "**{tests}** tests · **{pairs}** X → Y pairs · **{nodes}** constructs · {gaps} empty cells · {skipped} approved relationships skipped",
        "gm_skipped": "See the {n} skipped relationships (variables without a confirmed construct)",
        "gm_reason_iv": "IV not confirmed", "gm_reason_dv": "DV not confirmed", "gm_reason_both": "IV and DV not confirmed",
        "gm_f_years": "Publication year", "gm_f_main": "Main results only", "gm_f_est": "Estimator",
        "gm_f_type": "Relation type", "gm_f_all": "All",
        "gm_after_filter": "After filtering: {tests} tests, {pairs} pairs.",
        "gm_l_positive": "+ Positive", "gm_l_negative": "− Negative", "gm_l_mixed": "⚡ Mixed",
        "gm_l_ns": "○ Not significant", "gm_l_nonlinear": "∿ Nonlinear", "gm_l_empty": "Not tested (possible gap)",
        "gm_axis_x": "Dependent construct (Y)", "gm_axis_y": "Independent construct (X)",
        "gm_hover_tests": "{n} tests: +{pos} · −{neg} · ○{ns} · ∿{nl}",
        "gm_hover_papers": "Papers: {p}", "gm_hover_mods": "Moderators tested: {m}",
        "gm_hover_empty": "No test yet → possible gap",
        "gm_click_hint": "Click a cell to see its details, or choose a pair below.",
        "gm_pick": "X → Y pair", "gm_pick_none": "— Choose a pair —",
        "gm_pair_header": "#### {x} → {y}",
        "gm_pair_counts": "{n} tests (positive {pos}, negative {neg}, not significant {ns}, nonlinear {nl}) from {papers} papers.",
        "gm_pair_mods": "Moderators tested on this pair: {m}",
        "gm_pair_empty": "This pair has **no test** in the approved data: a possible gap. Step 6 (the agent) will judge whether it is worth studying.",
        "gm_c_paper": "Paper", "gm_c_year": "Year", "gm_c_raw": "Original relationship", "gm_c_sign": "Sign (adjusted)",
        "gm_c_flip": "Flipped?", "gm_c_role": "Role", "gm_c_est": "Estimator", "gm_c_main": "Main/Robust",
        "gm_c_page": "Page", "gm_c_quote": "Quote", "gm_c_check": "Quote check",
        "gm_flip_yes": "yes (polarity)",
        "gm_net_header": "### 🕸️ Construct network",
        "gm_net_hover": "{n}: {d} links",
        "gm_json": "📥 Download graph (JSON)",
        "gm_level": "Level",
        "gm_level_construct": "Constructs",
        "gm_level_family": "Construct families",
        "gm_no_families": "No family is confirmed yet. Group constructs in the 🔀 Normalization tab (🧩 Construct families). For now the map is shown at construct level.",
        "gm_no_family_note": "{n} constructs have no family, so they are shown under their own name: {names}",
        "gm_summary_family": "**{tests}** tests · **{pairs}** X → Y pairs · **{nodes}** families · {gaps} empty cells · {skipped} approved relationships skipped",
        "gm_c_constructs": "Constructs (X → Y)",
    },
    "🇹🇼 繁體中文": {
        "gm_header": "### 🗺️ 研究缺口地圖",
        "gm_intro": "列為自變數概念 (X)，欄為依變數概念 (Y)。每格計算 X → Y 在**已核准**且變數**已確認**概念的關係中被檢驗的次數。符號已依 polarity 調整。空白格是**潛在缺口**，不一定是真正的缺口：兩個概念可能本來就無關。",
        "gm_missing_lib": "缺少繪製地圖所需的套件：{err}。請在 .venv 中執行 `pip install networkx plotly` 後重新整理頁面。",
        "gm_no_tests": "尚無可繪製的檢驗。需要：已核准的關係（✅ 審核分頁）以及 IV、DV 已確認概念的變數（🔀 標準化分頁）。",
        "gm_summary": "**{tests}** 次檢驗 · **{pairs}** 組 X → Y · **{nodes}** 個概念 · {gaps} 個空白格 · 略過 {skipped} 個已核准關係",
        "gm_skipped": "查看 {n} 個被略過的關係（變數尚未確認概念）",
        "gm_reason_iv": "IV 未確認", "gm_reason_dv": "DV 未確認", "gm_reason_both": "IV 與 DV 皆未確認",
        "gm_f_years": "發表年份", "gm_f_main": "只顯示主要結果 (main)", "gm_f_est": "估計方法",
        "gm_f_type": "關係類型", "gm_f_all": "全部",
        "gm_after_filter": "篩選後：{tests} 次檢驗，{pairs} 組。",
        "gm_l_positive": "+ 正向", "gm_l_negative": "− 負向", "gm_l_mixed": "⚡ 結果矛盾",
        "gm_l_ns": "○ 不顯著", "gm_l_nonlinear": "∿ 非線性", "gm_l_empty": "尚未檢驗（潛在缺口）",
        "gm_axis_x": "依變數概念 (Y)", "gm_axis_y": "自變數概念 (X)",
        "gm_hover_tests": "{n} 次檢驗：+{pos} · −{neg} · ○{ns} · ∿{nl}",
        "gm_hover_papers": "論文：{p}", "gm_hover_mods": "已檢驗的調節變數：{m}",
        "gm_hover_empty": "尚無檢驗 → 潛在缺口",
        "gm_click_hint": "點選一格查看詳情，或在下方選擇一組。",
        "gm_pick": "X → Y 組合", "gm_pick_none": "— 選擇一組 —",
        "gm_pair_header": "#### {x} → {y}",
        "gm_pair_counts": "{n} 次檢驗（正向 {pos}、負向 {neg}、不顯著 {ns}、非線性 {nl}），來自 {papers} 篇論文。",
        "gm_pair_mods": "此組合上已檢驗的調節變數：{m}",
        "gm_pair_empty": "此組合在已核准資料中**尚無檢驗**：這是潛在缺口。第 6 步（代理）將評估是否值得研究。",
        "gm_c_paper": "論文", "gm_c_year": "年份", "gm_c_raw": "原始關係", "gm_c_sign": "符號（已調整）",
        "gm_c_flip": "反轉？", "gm_c_role": "角色", "gm_c_est": "方法", "gm_c_main": "主要/穩健",
        "gm_c_page": "頁", "gm_c_quote": "引文", "gm_c_check": "引文檢查",
        "gm_flip_yes": "是（polarity）",
        "gm_net_header": "### 🕸️ 概念網絡圖",
        "gm_net_hover": "{n}：{d} 個連結",
        "gm_json": "📥 下載圖譜 (JSON)",
        "gm_level": "顯示層級",
        "gm_level_construct": "概念",
        "gm_level_family": "概念群組",
        "gm_no_families": "尚未確認任何群組。請在 🔀 變數標準化 分頁（🧩 概念群組）進行歸組。目前地圖以概念層級顯示。",
        "gm_no_family_note": "{n} 個概念尚無群組，因此以其本身名稱顯示：{names}",
        "gm_summary_family": "**{tests}** 次檢驗 · **{pairs}** 組 X → Y · **{nodes}** 個群組 · {gaps} 個空白格 · 略過 {skipped} 個已核准關係",
        "gm_c_constructs": "概念（X → Y）",
    },
}

# Strings of the 💬 Chat for Gaps tab (step 6b).
AGENT_TEXT = {
    "🇻🇳 Tiếng Việt": {
        "ag_header": "### 💬 Chat Tìm Gap",
        "ag_intro": "Hỏi về một cặp X → Y hoặc một chủ đề. Gap do hàm Python tính từ quan hệ **đã duyệt**; AI chỉ viết lại thành Gap Card (tối đa 3 thẻ). Không gì được lưu cho tới khi bạn duyệt.",
        "ag_missing_lib": "Thiếu thư viện cho agent: {err}. Chạy `pip install -r requirements.txt` trong .venv rồi tải lại trang.",
        "ag_question": "Câu hỏi của bạn",
        "ag_placeholder": "Ví dụ: Còn khoảng trống nào về Transparency → Trust?",
        "ag_ask": "🔎 Tìm gap (gọi AI)",
        "ag_need_key": "Cần API key ở thanh bên để AI viết Gap Card.",
        "ag_empty_q": "Hãy nhập câu hỏi trước.",
        "ag_open": "Câu hỏi đang chờ duyệt",
        "ag_open_none": "— Chọn để mở lại —",
        "ag_current": "**Câu hỏi:** {q}",
        "ag_clarify": "Câu hỏi chưa nêu rõ khái niệm X hoặc Y nào có trong đồ thị. Hãy ghi thêm, hoặc để trống để tìm theo từ khóa.",
        "ag_clarify_input": "Bổ sung (X, Y hoặc chủ đề)",
        "ag_clarify_send": "Tiếp tục",
        "ag_not_found": "Không tìm thấy gap phù hợp trong dữ liệu đã duyệt. Hệ thống không bịa thêm gap.",
        "ag_unsupported": "Loại gap {types} chưa được hỗ trợ (chỉ có loại 1, 2, 3, 5, 6, 8).",
        "ag_llm_down": "AI không trả lời được nên chưa viết đủ thẻ. Kiểm tra key, model hoặc lượt miễn phí còn lại rồi hỏi lại.",
        "ag_skipped": "Đã bỏ qua {n} gap không viết được thẻ đạt yêu cầu.",
        "ag_failed": "Agent gặp lỗi: {err}",
        "ag_stopped": "Agent dừng đột ngột.",
        "ag_card_of": "Thẻ {i}/{n}",
        "ag_meta": "Loại {t}: {name} · Độ mạnh: {s} · Novelty: {nov}",
        "ag_type_1": "Bằng chứng trái ngược",
        "ag_type_2": "Khoảng trống kiến thức",
        "ag_type_3": "Bối cảnh",
        "ag_type_5": "Cách đo",
        "ag_type_6": "Lý thuyết",
        "ag_type_8": "Tác giả tự nêu",
        "ag_str_high": "cao",
        "ag_str_medium": "trung bình",
        "ag_str_low": "thấp",
        "ag_nov_not_checked": "⚪ chưa kiểm tra",
        "ag_f_title": "Tiêu đề",
        "ag_f_description": "Mô tả",
        "ag_f_research_question": "Câu hỏi nghiên cứu",
        "ag_citations": "Trích dẫn ({n}, chép từ dữ liệu, AI không sửa được)",
        "ag_c_paper": "Paper",
        "ag_c_page": "Trang",
        "ag_c_quote": "Câu trích",
        "ag_approve": "✅ Duyệt và lưu",
        "ag_approve_help": "Nếu bạn đã sửa chữ, bản sửa sẽ được lưu.",
        "ag_reject": "❌ Bỏ, lấy gap kế tiếp",
        "ag_empty_field": "Tiêu đề, mô tả và câu hỏi nghiên cứu không được để trống.",
        "ag_st_approved": "✅ đã duyệt",
        "ag_st_edited": "✏️ đã sửa và duyệt",
        "ag_st_rejected": "❌ đã bỏ",
        "ag_st_pending": "⏳ chờ duyệt",
        "ag_done": "Đã xem xong các thẻ của câu hỏi này.",
        "ag_saved_list": "📌 Gap đã duyệt ({n})",
        "ag_c_type": "Loại",
        "ag_c_status": "Trạng thái",
        "ag_c_date": "Ngày lưu",
        "ag_cell_btn": "💬 Hỏi agent về ô này",
        "ag_cell_q": "Còn khoảng trống nghiên cứu nào về {x} → {y}?",
        "msg_busy_agent": "⏳ Agent đang tìm gap. Các nút tạm khóa cho tới khi xong.",
        "ev_agent_router": "Đọc câu hỏi",
        "ev_agent_query": "Tìm được {n} gap phù hợp bằng Python",
        "ev_agent_write": "Viết Gap Card (lần {attempt})",
        "ev_agent_saved": "Đã lưu gap được duyệt",
        "ev_agent_already_saved": "Gap này đã được lưu trước đó",
        "ag_nov_looks_new": "🟢 có vẻ mới",
        "ag_nov_partly_done": "🟡 đã làm một phần",
        "ag_nov_maybe_done": "🔴 có thể đã có người làm",
        "ag_nov_basis": "Dựa trên tóm tắt của {n} paper (tìm thấy {found}) trên OpenAlex, tìm ngày {date}. Chỉ đọc tóm tắt nên có thể sai.",
        "ag_nov_queries": "Từ khóa đã tìm: {q}",
        "ag_nov_why_no_key": "Chưa có OpenAlex API key ở thanh bên.",
        "ag_nov_why_no_query": "Không tạo được từ khóa tìm kiếm.",
        "ag_nov_why_no_abstract": "Không tìm được paper nào có tóm tắt.",
        "ag_nov_why_too_few": "Đọc được quá ít tóm tắt để kết luận.",
        "ag_nov_why_incomplete": "OpenAlex trả kết quả chưa đầy đủ.",
        "ag_nov_why_llm_unavailable": "AI không đọc được các tóm tắt.",
        "ag_nov_why_openalex": "OpenAlex báo lỗi ({code}).",
        "ag_related": "📚 Paper liên quan ngoài thư viện ({n})",
        "ag_c_verdict": "Đánh giá",
        "ag_c_why": "Lý do (AI)",
        "ag_c_year": "Năm",
        "ag_c_doi": "DOI",
        "ag_verdict_same": "🔴 trùng",
        "ag_verdict_similar": "🟡 gần giống",
        "ag_save_related": "📥 Thêm vào danh sách đọc",
        "ag_related_saved": "Đã thêm {n} paper mới vào danh sách đọc (tab Tìm tài liệu).",
        "ev_critic_search": "Critic tìm trên OpenAlex ({n} lượt)",
        "ev_critic_read": "Critic đọc {n} tóm tắt",
        "ev_critic_label": "Critic xong: đọc {read}/{found} paper",
        "rm_header": "#### 🧩 Từ gap ra mô hình nghiên cứu",
        "rm_intro": "Chọn một gap **đã duyệt**. Python dựng sơ đồ, bảng đo, lý thuyết và phương pháp từ dữ liệu đã duyệt; AI chỉ viết câu giả thuyết.",
        "rm_note": "Đây là bản nháp để bàn với giáo viên hướng dẫn, chưa phải mô hình cuối cùng.",
        "rm_gap": "Gap đã duyệt",
        "rm_need_pair": "Gap này chưa có đủ X và Y. Hãy chọn một cặp khái niệm.",
        "rm_x": "X (nguyên nhân)",
        "rm_y": "Y (kết quả)",
        "rm_same": "X và Y phải khác nhau.",
        "rm_build": "🧩 Dựng mô hình (gọi AI)",
        "rm_hyps": "Giả thuyết",
        "rm_template": "AI không trả lời đạt yêu cầu nên câu này dùng mẫu có sẵn.",
        "rm_theory": "Lý thuyết nền: {t}",
        "rm_measures": "Thang đo đã dùng",
        "rm_page_note": "Trang là trang PDF của kết quả có dùng thang đo đó.",
        "rm_no_measure": "Chưa có thang đo trong dữ liệu đã duyệt",
        "rm_theories": "Lý thuyết trong các paper",
        "rm_methods": "Phương pháp đã dùng",
        "rm_c_construct": "Khái niệm",
        "rm_c_variable": "Biến gốc",
        "rm_c_measure": "Cách đo",
        "rm_c_theory": "Lý thuyết",
        "rm_c_method": "Phương pháp",
        "rm_c_n": "Số kiểm định",
        "rm_c_text": "Nội dung",
        "rm_c_id": "Mã",
        "rm_model": "Mô hình",
        "rm_citations": "Trích dẫn của gap",
        "rm_note_label": "Lưu ý",
        "rm_diagram_alt": "Sơ đồ mô hình nghiên cứu",
        "rm_approve": "✅ Duyệt và lưu mô hình",
        "rm_reject": "❌ Bỏ mô hình",
        "rm_empty": "Câu giả thuyết không được để trống.",
        "rm_saved": "📌 Mô hình đã duyệt ({n})",
        "rm_pick": "Mô hình",
        "rm_xlsx": "⬇️ Excel",
        "rm_docx": "⬇️ Word",
        "rm_gap_gone": "Không tìm thấy gap này trong danh sách đã duyệt.",
        "rm_support": "📚 {n} paper trong thư viện kiểm định quan hệ này: {papers} (+{pos} · −{neg} · ns {ns})",
        "rm_support_theory": "Lý thuyết các paper này dùng: {t}",
        "rm_legs": "🧩 Chưa paper nào kiểm định đường gián tiếp, nhưng hai đoạn X → M và M → Y đã được kiểm định: {papers}",
        "rm_needs_cite": "Chưa có dòng nào trong thư viện kiểm định quan hệ này: cần thêm trích dẫn.",
        "rm_query": "Truy vấn gợi ý (dán vào OpenAlex hoặc Google Scholar):",
        "rm_oa_btn": "🔎 Tìm trên OpenAlex",
        "rm_oa_nokey": "Thêm OpenAlex API key trong Cài đặt để tìm trực tiếp trong app.",
        "rm_oa_none": "OpenAlex không trả về kết quả nào.",
        "rm_oa_err": "OpenAlex lỗi: {e}",
        "rm_oa_found": "{n} kết quả từ OpenAlex (chưa có trong thư viện; thêm ở 1. Thư viện nếu phù hợp):",
        "rm_edit": "✏️ Chỉnh mô hình: thêm biến từ thư viện, bỏ giả thuyết",
        "rm_edit_help": "Gợi ý chỉ lấy từ các dòng đã duyệt (số paper ủng hộ ở cuối mỗi dòng). Sau khi chọn, bấm Dựng lại: Python dựng lại sơ đồ và bằng chứng, AI viết lại câu giả thuyết.",
        "rm_add": "Thêm vào mô hình",
        "rm_drop": "Bỏ giả thuyết",
        "rm_rebuild": "🔁 Dựng lại với các thay đổi (gọi AI)",
        "rm_no_change": "Chưa chọn thay đổi nào.",
        "rm_no_suggest": "Thư viện chưa có biến nào để gợi ý thêm cho mô hình này.",
        "rm_sug_antecedent": "Nguyên nhân khác: {name} → {y}",
        "rm_sug_outcome": "Kết quả khác: {x} → {name}",
        "rm_sug_mediator": "Trung gian: {x} → [{name}] → {y}",
        "rm_sug_moderator": "Điều tiết: {name} điều tiết {x} → {y}",
        "rm_sug_papers": "{n} paper",
        "rm_c_support": "Bằng chứng trong thư viện",
        "rm_c_query": "Truy vấn tìm thêm",
        "rm_st_tested": "Đã kiểm định",
        "rm_st_legs_only": "Chỉ có hai đoạn",
        "rm_st_needs_citation": "Cần trích dẫn",
        "ev_model_structure": "Dựng cấu trúc mô hình ({n} giả thuyết)",
        "ev_model_write": "Viết giả thuyết (lần {attempt})",
        "ev_model_saved": "Đã lưu mô hình",
    },
    "🇬🇧 English": {
        "ag_header": "### 💬 Chat for Gaps",
        "ag_intro": "Ask about an X → Y pair or a topic. Gaps are computed by Python from **approved** relationships; the AI only writes them up as Gap Cards (at most 3). Nothing is saved until you approve.",
        "ag_missing_lib": "A library for the agent is missing: {err}. Run `pip install -r requirements.txt` in .venv, then reload the page.",
        "ag_question": "Your question",
        "ag_placeholder": "For example: what is still missing about Transparency → Trust?",
        "ag_ask": "🔎 Find gaps (calls AI)",
        "ag_need_key": "An API key in the sidebar is needed so the AI can write Gap Cards.",
        "ag_empty_q": "Please type a question first.",
        "ag_open": "Questions waiting for review",
        "ag_open_none": "— Select to reopen —",
        "ag_current": "**Question:** {q}",
        "ag_clarify": "The question names no X or Y construct of the graph. Add one, or leave it empty to search by keywords.",
        "ag_clarify_input": "More detail (X, Y or topic)",
        "ag_clarify_send": "Continue",
        "ag_not_found": "No matching gap was found in the approved data. The app does not make one up.",
        "ag_unsupported": "Gap type {types} is not supported yet (only types 1, 2, 3, 5, 6, 8).",
        "ag_llm_down": "The AI could not answer, so not every card was written. Check the key, the model or the free calls left, then ask again.",
        "ag_skipped": "{n} gap(s) were skipped: no acceptable card could be written.",
        "ag_failed": "The agent failed: {err}",
        "ag_stopped": "The agent stopped unexpectedly.",
        "ag_card_of": "Card {i}/{n}",
        "ag_meta": "Type {t}: {name} · Strength: {s} · Novelty: {nov}",
        "ag_type_1": "Conflicting evidence",
        "ag_type_2": "Knowledge void",
        "ag_type_3": "Context",
        "ag_type_5": "Measurement",
        "ag_type_6": "Theory",
        "ag_type_8": "Author-stated",
        "ag_str_high": "high",
        "ag_str_medium": "medium",
        "ag_str_low": "low",
        "ag_nov_not_checked": "⚪ not checked",
        "ag_f_title": "Title",
        "ag_f_description": "Description",
        "ag_f_research_question": "Research question",
        "ag_citations": "Citations ({n}, copied from the data, the AI cannot change them)",
        "ag_c_paper": "Paper",
        "ag_c_page": "Page",
        "ag_c_quote": "Quote",
        "ag_approve": "✅ Approve and save",
        "ag_approve_help": "If you changed the text, your version is saved.",
        "ag_reject": "❌ Reject, take the next gap",
        "ag_empty_field": "Title, description and research question cannot be empty.",
        "ag_st_approved": "✅ approved",
        "ag_st_edited": "✏️ edited and approved",
        "ag_st_rejected": "❌ rejected",
        "ag_st_pending": "⏳ waiting",
        "ag_done": "All cards of this question were reviewed.",
        "ag_saved_list": "📌 Approved gaps ({n})",
        "ag_c_type": "Type",
        "ag_c_status": "Status",
        "ag_c_date": "Saved on",
        "ag_cell_btn": "💬 Ask the agent about this cell",
        "ag_cell_q": "What research gaps are there about {x} → {y}?",
        "msg_busy_agent": "⏳ The agent is working. Buttons are locked until it finishes.",
        "ev_agent_router": "Reading the question",
        "ev_agent_query": "Python found {n} matching gap(s)",
        "ev_agent_write": "Writing a Gap Card (attempt {attempt})",
        "ev_agent_saved": "Approved gap saved",
        "ev_agent_already_saved": "This gap was saved before",
        "ag_nov_looks_new": "🟢 looks new",
        "ag_nov_partly_done": "🟡 partly done",
        "ag_nov_maybe_done": "🔴 may already be done",
        "ag_nov_basis": "Based on the abstracts of {n} papers ({found} found) on OpenAlex, searched on {date}. Abstracts only, so it can be wrong.",
        "ag_nov_queries": "Searches: {q}",
        "ag_nov_why_no_key": "No OpenAlex API key in the sidebar.",
        "ag_nov_why_no_query": "No search query could be made.",
        "ag_nov_why_no_abstract": "No paper with an abstract was found.",
        "ag_nov_why_too_few": "Too few abstracts were read to decide.",
        "ag_nov_why_incomplete": "OpenAlex returned incomplete results.",
        "ag_nov_why_llm_unavailable": "The AI could not read the abstracts.",
        "ag_nov_why_openalex": "OpenAlex reported an error ({code}).",
        "ag_related": "📚 Related papers outside the library ({n})",
        "ag_c_verdict": "Verdict",
        "ag_c_why": "Why (AI)",
        "ag_c_year": "Year",
        "ag_c_doi": "DOI",
        "ag_verdict_same": "🔴 same",
        "ag_verdict_similar": "🟡 similar",
        "ag_save_related": "📥 Add to the reading list",
        "ag_related_saved": "{n} new paper(s) added to the reading list (Find Papers tab).",
        "ev_critic_search": "Critic searches OpenAlex ({n} searches)",
        "ev_critic_read": "Critic reads {n} abstracts",
        "ev_critic_label": "Critic done: {read} of {found} papers read",
        "rm_header": "#### 🧩 From gap to research model",
        "rm_intro": "Choose an **approved** gap. Python builds the diagram, the measures, the theories and the methods from approved data; the AI only writes the hypothesis sentences.",
        "rm_note": "This is a draft to discuss with your advisor, not a final model.",
        "rm_gap": "Approved gap",
        "rm_need_pair": "This gap has no complete X and Y. Choose a pair of constructs.",
        "rm_x": "X (cause)",
        "rm_y": "Y (effect)",
        "rm_same": "X and Y must be different.",
        "rm_build": "🧩 Build model (calls AI)",
        "rm_hyps": "Hypotheses",
        "rm_template": "The AI gave no usable answer, so this sentence is a template.",
        "rm_theory": "Base theory: {t}",
        "rm_measures": "Measures used",
        "rm_page_note": "The page is the PDF page of the result that uses the measure.",
        "rm_no_measure": "No measure in the approved data",
        "rm_theories": "Theories in the papers",
        "rm_methods": "Methods used",
        "rm_c_construct": "Construct",
        "rm_c_variable": "Original variable",
        "rm_c_measure": "Measure",
        "rm_c_theory": "Theory",
        "rm_c_method": "Method",
        "rm_c_n": "Tests",
        "rm_c_text": "Text",
        "rm_c_id": "ID",
        "rm_model": "Model",
        "rm_citations": "Citations of the gap",
        "rm_note_label": "Note",
        "rm_diagram_alt": "Research model diagram",
        "rm_approve": "✅ Approve and save the model",
        "rm_reject": "❌ Reject the model",
        "rm_empty": "A hypothesis cannot be empty.",
        "rm_saved": "📌 Approved models ({n})",
        "rm_pick": "Model",
        "rm_xlsx": "⬇️ Excel",
        "rm_docx": "⬇️ Word",
        "rm_gap_gone": "This gap is not in the approved list.",
        "rm_support": "📚 {n} library papers test this link: {papers} (+{pos} · −{neg} · ns {ns})",
        "rm_support_theory": "Theories these papers use: {t}",
        "rm_legs": "🧩 No paper tests the indirect path itself, but X → M and M → Y are both tested: {papers}",
        "rm_needs_cite": "No row in the library tests this link: it needs citations.",
        "rm_query": "Suggested search (paste into OpenAlex or Google Scholar):",
        "rm_oa_btn": "🔎 Search OpenAlex",
        "rm_oa_nokey": "Add an OpenAlex API key in Settings to search from the app.",
        "rm_oa_none": "OpenAlex returned no results.",
        "rm_oa_err": "OpenAlex error: {e}",
        "rm_oa_found": "{n} results from OpenAlex (not in the library; add them in 1. Library if they fit):",
        "rm_edit": "✏️ Edit the model: add variables from the library, drop hypotheses",
        "rm_edit_help": "Suggestions come from approved rows only (the number of backing papers is at the end of each line). After choosing, press Rebuild: Python rebuilds the diagram and the evidence, the AI writes the hypotheses again.",
        "rm_add": "Add to the model",
        "rm_drop": "Drop hypotheses",
        "rm_rebuild": "🔁 Rebuild with these changes (calls AI)",
        "rm_no_change": "No change selected.",
        "rm_no_suggest": "The library has no variable to suggest for this model yet.",
        "rm_sug_antecedent": "Other antecedent: {name} → {y}",
        "rm_sug_outcome": "Other outcome: {x} → {name}",
        "rm_sug_mediator": "Mediator: {x} → [{name}] → {y}",
        "rm_sug_moderator": "Moderator: {name} moderates {x} → {y}",
        "rm_sug_papers": "{n} papers",
        "rm_c_support": "Library evidence",
        "rm_c_query": "Search query",
        "rm_st_tested": "Tested",
        "rm_st_legs_only": "Legs only",
        "rm_st_needs_citation": "Needs citation",
        "ev_model_structure": "Building the model structure ({n} hypotheses)",
        "ev_model_write": "Writing the hypotheses (attempt {attempt})",
        "ev_model_saved": "Model saved",
    },
    "🇹🇼 繁體中文": {
        "ag_header": "### 💬 尋找研究缺口",
        "ag_intro": "可詢問某組 X → Y 或某個主題。缺口由 Python 從**已核准**的關係計算，AI 只負責撰寫成缺口卡（最多 3 張）。未經您核准不會儲存任何內容。",
        "ag_missing_lib": "缺少代理所需的函式庫：{err}。請在 .venv 執行 `pip install -r requirements.txt` 後重新載入頁面。",
        "ag_question": "您的問題",
        "ag_placeholder": "例如：Transparency → Trust 還有哪些研究缺口？",
        "ag_ask": "🔎 尋找缺口（呼叫 AI）",
        "ag_need_key": "需要在側邊欄填入 API 金鑰，AI 才能撰寫缺口卡。",
        "ag_empty_q": "請先輸入問題。",
        "ag_open": "等待審閱的問題",
        "ag_open_none": "— 選擇以重新開啟 —",
        "ag_current": "**問題：** {q}",
        "ag_clarify": "問題中未提到圖譜裡的 X 或 Y 概念。請補充，或留空以關鍵字搜尋。",
        "ag_clarify_input": "補充說明（X、Y 或主題）",
        "ag_clarify_send": "繼續",
        "ag_not_found": "在已核准的資料中找不到符合的缺口。系統不會自行編造。",
        "ag_unsupported": "尚不支援缺口類型 {types}（僅支援 1、2、3、5、6、8）。",
        "ag_llm_down": "AI 無法回應，因此未能寫完所有卡片。請檢查金鑰、模型或剩餘免費次數後再試。",
        "ag_skipped": "已略過 {n} 個無法寫出合格卡片的缺口。",
        "ag_failed": "代理發生錯誤：{err}",
        "ag_stopped": "代理意外停止。",
        "ag_card_of": "卡片 {i}/{n}",
        "ag_meta": "類型 {t}：{name} · 強度：{s} · 新穎性：{nov}",
        "ag_type_1": "證據矛盾",
        "ag_type_2": "知識空白",
        "ag_type_3": "情境",
        "ag_type_5": "測量方式",
        "ag_type_6": "理論",
        "ag_type_8": "作者自述",
        "ag_str_high": "高",
        "ag_str_medium": "中",
        "ag_str_low": "低",
        "ag_nov_not_checked": "⚪ 尚未檢查",
        "ag_f_title": "標題",
        "ag_f_description": "描述",
        "ag_f_research_question": "研究問題",
        "ag_citations": "引文（{n} 筆，直接取自資料，AI 無法更動）",
        "ag_c_paper": "論文",
        "ag_c_page": "頁",
        "ag_c_quote": "引文",
        "ag_approve": "✅ 核准並儲存",
        "ag_approve_help": "若您修改了文字，將儲存您的版本。",
        "ag_reject": "❌ 拒絕，換下一個缺口",
        "ag_empty_field": "標題、描述與研究問題不可為空。",
        "ag_st_approved": "✅ 已核准",
        "ag_st_edited": "✏️ 修改後核准",
        "ag_st_rejected": "❌ 已拒絕",
        "ag_st_pending": "⏳ 待審閱",
        "ag_done": "此問題的卡片已全部審閱。",
        "ag_saved_list": "📌 已核准的缺口（{n}）",
        "ag_c_type": "類型",
        "ag_c_status": "狀態",
        "ag_c_date": "儲存日期",
        "ag_cell_btn": "💬 向代理詢問此格",
        "ag_cell_q": "關於 {x} → {y} 還有哪些研究缺口？",
        "msg_busy_agent": "⏳ 代理正在尋找缺口，完成前按鈕暫時鎖定。",
        "ev_agent_router": "解讀問題",
        "ev_agent_query": "Python 找到 {n} 個符合的缺口",
        "ev_agent_write": "撰寫缺口卡（第 {attempt} 次）",
        "ev_agent_saved": "已儲存核准的缺口",
        "ev_agent_already_saved": "此缺口先前已儲存",
        "ag_nov_looks_new": "🟢 看似新穎",
        "ag_nov_partly_done": "🟡 部分已有研究",
        "ag_nov_maybe_done": "🔴 可能已有人研究",
        "ag_nov_basis": "依據 OpenAlex 上 {n} 篇論文的摘要（共找到 {found} 篇），搜尋日期 {date}。僅讀摘要，可能有誤。",
        "ag_nov_queries": "搜尋詞：{q}",
        "ag_nov_why_no_key": "側邊欄尚未設定 OpenAlex API 金鑰。",
        "ag_nov_why_no_query": "無法產生搜尋詞。",
        "ag_nov_why_no_abstract": "找不到含摘要的論文。",
        "ag_nov_why_too_few": "可讀摘要太少，無法判斷。",
        "ag_nov_why_incomplete": "OpenAlex 回傳的結果不完整。",
        "ag_nov_why_llm_unavailable": "AI 無法判讀摘要。",
        "ag_nov_why_openalex": "OpenAlex 回報錯誤（{code}）。",
        "ag_related": "📚 文獻庫外的相關論文（{n}）",
        "ag_c_verdict": "判斷",
        "ag_c_why": "理由（AI）",
        "ag_c_year": "年份",
        "ag_c_doi": "DOI",
        "ag_verdict_same": "🔴 相同",
        "ag_verdict_similar": "🟡 相近",
        "ag_save_related": "📥 加入閱讀清單",
        "ag_related_saved": "已將 {n} 篇新論文加入閱讀清單（尋找文獻分頁）。",
        "ev_critic_search": "評審在 OpenAlex 搜尋（{n} 次）",
        "ev_critic_read": "評審閱讀 {n} 篇摘要",
        "ev_critic_label": "評審完成：已讀 {read}/{found} 篇",
        "rm_header": "#### 🧩 從缺口到研究模型",
        "rm_intro": "選擇一個**已核准**的缺口。Python 依已核准的資料建立模型圖、測量表、理論與方法；AI 只撰寫假說句子。",
        "rm_note": "這是與指導教授討論用的草稿，並非最終模型。",
        "rm_gap": "已核准的缺口",
        "rm_need_pair": "此缺口缺少完整的 X 與 Y，請選擇一組概念。",
        "rm_x": "X（原因）",
        "rm_y": "Y（結果）",
        "rm_same": "X 與 Y 必須不同。",
        "rm_build": "🧩 建立模型（呼叫 AI）",
        "rm_hyps": "假說",
        "rm_template": "AI 未給出可用答案，此句使用範本。",
        "rm_theory": "基礎理論：{t}",
        "rm_measures": "已使用的測量",
        "rm_page_note": "頁碼為使用該測量之結果所在的 PDF 頁。",
        "rm_no_measure": "已核准資料中無測量",
        "rm_theories": "論文中的理論",
        "rm_methods": "已使用的方法",
        "rm_c_construct": "概念",
        "rm_c_variable": "原始變數",
        "rm_c_measure": "測量方式",
        "rm_c_theory": "理論",
        "rm_c_method": "方法",
        "rm_c_n": "檢驗數",
        "rm_c_text": "內容",
        "rm_c_id": "代碼",
        "rm_model": "模型",
        "rm_citations": "缺口引文",
        "rm_note_label": "注意",
        "rm_diagram_alt": "研究模型圖",
        "rm_approve": "✅ 核准並儲存模型",
        "rm_reject": "❌ 拒絕模型",
        "rm_empty": "假說不可為空。",
        "rm_saved": "📌 已核准的模型（{n}）",
        "rm_pick": "模型",
        "rm_xlsx": "⬇️ Excel",
        "rm_docx": "⬇️ Word",
        "rm_gap_gone": "已核准清單中找不到此缺口。",
        "rm_support": "📚 資料庫中有 {n} 篇論文檢驗此關係：{papers}（+{pos} · −{neg} · ns {ns}）",
        "rm_support_theory": "這些論文使用的理論：{t}",
        "rm_legs": "🧩 尚無論文檢驗此間接路徑，但 X → M 與 M → Y 均已被檢驗：{papers}",
        "rm_needs_cite": "資料庫中沒有任何資料列檢驗此關係：需要補充引用。",
        "rm_query": "建議搜尋字串（可貼到 OpenAlex 或 Google Scholar）：",
        "rm_oa_btn": "🔎 在 OpenAlex 搜尋",
        "rm_oa_nokey": "請在設定中加入 OpenAlex API 金鑰，即可在應用程式內搜尋。",
        "rm_oa_none": "OpenAlex 沒有傳回任何結果。",
        "rm_oa_err": "OpenAlex 錯誤：{e}",
        "rm_oa_found": "OpenAlex 傳回 {n} 筆結果（尚未在資料庫中；適合的話請在「1. 資料庫」加入）：",
        "rm_edit": "✏️ 編輯模型：從資料庫加入變數、刪除假設",
        "rm_edit_help": "建議只來自已核准的資料列（每行末尾為支持的論文數）。選好後按「重新建立」：Python 重建圖與證據，AI 重寫假設句。",
        "rm_add": "加入模型",
        "rm_drop": "刪除假設",
        "rm_rebuild": "🔁 依變更重新建立（呼叫 AI）",
        "rm_no_change": "尚未選擇任何變更。",
        "rm_no_suggest": "資料庫中暫無可為此模型建議的變數。",
        "rm_sug_antecedent": "其他前因：{name} → {y}",
        "rm_sug_outcome": "其他結果：{x} → {name}",
        "rm_sug_mediator": "中介：{x} → [{name}] → {y}",
        "rm_sug_moderator": "調節：{name} 調節 {x} → {y}",
        "rm_sug_papers": "{n} 篇論文",
        "rm_c_support": "資料庫證據",
        "rm_c_query": "搜尋字串",
        "rm_st_tested": "已檢驗",
        "rm_st_legs_only": "僅有兩段",
        "rm_st_needs_citation": "需要引用",
        "ev_model_structure": "建立模型結構（{n} 個假說）",
        "ev_model_write": "撰寫假說（第 {attempt} 次）",
        "ev_model_saved": "模型已儲存",
    },
}

from ui.v2.i18n_ab import AB_TEXT  # noqa: E402  (batches A / B: strings shared with streamlit_app.py)
from ui.v2.i18n_b3 import B3_TEXT  # noqa: E402  (redesign batch 3: strings shared with streamlit_app.py)

for _extra in (UPLOAD_TEXT, REVIEW_TEXT, OPENALEX_TEXT, DOI_TEXT, EDIT_TEXT, NORM_TEXT, GRAPH_TEXT,
               AGENT_TEXT, API_TEXT, AB_TEXT, B3_TEXT):
    for _lang, _strings in _extra.items():
        LANGUAGES[_lang].update(_strings)

st.set_page_config(page_title="Research EZ", layout="wide")

# Keep the language bar and the tab bar at the top of the screen while scrolling
# (CSS 'position: sticky'). The selectors depend on how Streamlit 1.67 builds the page:
# - st.container(key="lang_bar") gets the class .st-key-lang_bar; its parent wrapper
#   (data-testid="stLayoutWrapper") is the element that must stick.
# - the tab bar is the [role="tablist"] element inside st.tabs(key="main_tab").
# 3.75rem = height of Streamlit's own top header; LANG_BAR_PX = height of the language bar.
# If a Streamlit upgrade changes the page structure, the bars simply scroll away again.
LANG_BAR_PX = 68
from ui.v2.theme_tokens import page_background  # same page colour as .streamlit/config.toml (FB-89)
_BG = page_background(st.context.theme.type)
st.html(f"""<style>
[data-testid="stLayoutWrapper"]:has(> .st-key-lang_bar) {{
  position: sticky; top: 3.75rem; z-index: 990; background-color: {_BG};
}}
.st-key-main_tab [role="tablist"] {{
  position: sticky; top: calc(3.75rem + {LANG_BAR_PX}px); z-index: 989;
  background-color: {_BG};
}}
</style>""")

# One language for both interfaces: streamlit_app.py keeps its choice in st.session_state["v2_lang"]
# (same language names as LANGUAGES). The classic bar starts from it and writes back to it.
def _classic_lang_changed():
    st.session_state["v2_lang"] = st.session_state["classic_lang"]


# EMBED: the section code ("ingest", "find", "analyze", "review", "normalize", "graph", "chat")
# when streamlit_app.py shows ONE section of this script inside one of its screens (ui/classic_embed.py).
# Then there is no language bar, no title, no sidebar and no tab bar: the new interface has them.
EMBED = st.session_state.get("_classic_embed")


def _show(section: str) -> bool:
    return EMBED is None or EMBED == section


if EMBED:
    selected_lang = st.session_state.get("v2_lang") if st.session_state.get("v2_lang") in LANGUAGES \
        else list(LANGUAGES)[0]
else:
    if st.session_state.get("v2_lang") in LANGUAGES and st.session_state.get("classic_lang") != st.session_state["v2_lang"]:
        st.session_state["classic_lang"] = st.session_state["v2_lang"]
    with st.container(key="lang_bar"):
        selected_lang = st.radio("🌐 Language / Ngôn ngữ / 語言:", options=list(LANGUAGES.keys()),
                                 horizontal=True, key="classic_lang", on_change=_classic_lang_changed)
text = LANGUAGES[selected_lang]
if not EMBED:
    st.title(text["title"])

# A running analysis (thread + queue) lives in session_state, so it survives reruns.
# While it runs, every widget that could start another command is disabled (BUSY).
JOB = st.session_state.get("job")
BUSY = JOB is not None
if BUSY:
    _kind = JOB.get("kind", "analysis")
    st.info(text["msg_busy"].format(key=JOB["citekey"]) if _kind == "analysis" else text[f"msg_busy_{_kind}"])
AG_AREA = None  # where the chat tab shows the progress of the agent (filled in that tab)
NM_AREAS = {}   # where the normalization tab shows the progress of its AI jobs (filled in that tab)


# ============================================================ sidebar
# API keys and models: shared with the Settings screen of streamlit_app.py (ui/api_settings.py).
if EMBED:   # keys and models are edited on the Settings screen; here they are only read
    _api = current_api_settings()
else:
    with st.sidebar:
        st.header(text["sidebar_header"])
        _api = render_api_settings(text, BUSY)
openrouter_key, openrouter_choice = _api["openrouter_key"], _api["openrouter_choice"]
gemini_key, gemini_choice, openalex_key = _api["gemini_key"], _api["gemini_choice"], _api["openalex_key"]


# Remember the open tab across reruns (st.rerun, buttons, language change): stay where the
# user is until they click another tab. The tab labels change with the language, so the
# position is kept by index.
TAB_LABELS = [text["tab_ingest"], text["tab_find"], text["tab_analyze"], text["tab_review"],
              text["tab_normalize"], text["tab_graph"], text["tab_chat"]]
if EMBED:   # one section only, drawn straight into the screen of the new interface
    tab1 = tab_find = tab_an = tab_rev = tab2 = tab3 = tab4 = st.container()
else:
    _prev_tab = st.session_state.get("main_tab")
    if _prev_tab not in TAB_LABELS:
        _old_labels = st.session_state.get("main_tab_labels", [])
        _idx = _old_labels.index(_prev_tab) if _prev_tab in _old_labels else 0
        st.session_state["main_tab"] = TAB_LABELS[_idx]
    st.session_state["main_tab_labels"] = TAB_LABELS
    tab1, tab_find, tab_an, tab_rev, tab2, tab3, tab4 = st.tabs(TAB_LABELS, key="main_tab", on_change="rerun")

# ============================================================ TAB 1: MANAGE PAPERS
def check_pending_dois(rows):
    """Clean each row's DOI and set doi_status: ✅ valid and new, ❌ missing/invalid,
    ⚠️ already in the library or repeated in this batch. Returns the rows (changed in place)."""
    in_lib = library_dois()
    seen = {}
    for row in rows:
        doi = openalex.normalize_doi(row.get("doi") or "")
        if doi:
            row["doi"] = doi
            seen[doi] = seen.get(doi, 0) + 1
    for row in rows:
        doi = openalex.normalize_doi(row.get("doi") or "")
        if not doi:
            row["doi_status"] = "❌"
        elif doi in in_lib or seen.get(doi, 0) > 1:
            row["doi_status"] = "⚠️"
        else:
            row["doi_status"] = "✅"
    return rows


def assign_ids(rows):
    """Give every pending row a unique citekey (library + rows above it)."""
    taken = set(existing_citekeys())
    for row in rows:
        row["citekey"] = make_citekey(row["first_author"], row["year"], taken)
        taken.add(row["citekey"])


DELETED_DIR = Path("data/deleted")
GOLD_DIR = Path("eval/gold")


def _forget_citekey_in_session(citekey: str) -> None:
    """Drop widget values that may still point to a renamed or deleted paper."""
    for k in ("rev_pick", "an_pick", "sb_lib", f"rev_view_{citekey}"):
        st.session_state.pop(k, None)


def _move_run_time(old: str, new: Optional[str]) -> None:
    """Rename (or drop, if new is None) a paper's saved analysis time in data/run_times.json.
    (Defined here, before the tabs, so it does not rely on helpers defined further down.)"""
    path = Path("data") / "run_times.json"
    try:
        times = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if old in times:
        value = times.pop(old)
        if new:
            times[new] = value
        try:
            path.write_text(json.dumps(times, indent=2), encoding="utf-8")
        except OSError:
            pass


@st.dialog(" ")
def edit_paper_dialog(citekey: str):
    """Pop-up: edit title, authors, year, journal, DOI and the ID of one paper."""
    p = get_paper(citekey) or {}
    st.markdown(text["ed_title"])
    new_id = st.text_input(text["ed_id"], value=citekey, key=f"ed_id_{citekey}", help=text["ed_id_note"])
    title = st.text_input(text["ed_title_f"], value=p.get("title") or "", key=f"ed_t_{citekey}")
    authors = st.text_input(text["ed_authors"], value=p.get("authors") or "", key=f"ed_a_{citekey}")
    c1, c2 = st.columns([1, 2])
    year = c1.number_input(text["ed_year"], min_value=1900, max_value=2100, step=1,
                           value=int(p["year"]) if p.get("year") else None, key=f"ed_y_{citekey}")
    journal = c2.text_input(text["ed_journal"], value=p.get("journal") or "", key=f"ed_j_{citekey}")
    doi_in = st.text_input(text["ed_doi"], value=p.get("doi") or "", key=f"ed_d_{citekey}")
    if new_id.strip() != citekey and (GOLD_DIR / f"{citekey}.json").exists():
        st.warning(text["ed_gold_warn"].format(key=citekey))
    c_save, c_cancel = st.columns(2)
    if c_save.button(text["ed_save"], type="primary", use_container_width=True, key=f"ed_save_{citekey}"):
        doi = openalex.normalize_doi(doi_in)
        owner = doi_owner(doi, except_citekey=citekey) if doi else None
        if not doi:
            st.error(text["ed_bad_doi"])
            return
        if owner:
            st.error(text["ed_doi_taken"].format(key=owner))
            return
        update_paper_info(citekey, title.strip(), authors.strip(), int(year) if year else None,
                          journal.strip(), doi)
        new_id = new_id.strip()
        if new_id != citekey:
            try:
                res = rename_paper(citekey, new_id, PAPERS_DIR)
            except ValueError as e:
                key = "ed_bad_id" if str(e) == "bad_id" else "ed_id_taken"
                st.error(text[key].format(key=new_id))
                return
            _move_run_time(citekey, new_id)
            st.session_state.lib_msg = text["ed_renamed"].format(old=citekey, new=new_id,
                                                                pages=res["pages"], rels=res["relationships"])
        else:
            st.session_state.lib_msg = text["ed_saved"].format(key=citekey)
        _forget_citekey_in_session(citekey)
        st.rerun()
    if c_cancel.button(text["ed_cancel"], use_container_width=True, key=f"ed_cancel_{citekey}"):
        st.rerun()


@st.dialog(" ")
def delete_paper_dialog(citekey: str):
    """Pop-up: confirm deleting one paper (database rows; the PDF goes to data/deleted/)."""
    n = delete_preview(citekey)
    st.markdown(text["del_title"])
    st.markdown(text["del_body"].format(key=citekey, pages=n["pages"], rels=n["relationships"],
                                        appr=n["approved"]))
    if n["variables"] or n["constructs"] or n["families"]:
        st.markdown(text["del_cascade"].format(vars=n["variables"], cons=n["constructs"], fams=n["families"]))
    c_yes, c_no = st.columns(2)
    if c_yes.button(text["del_yes"], type="primary", use_container_width=True, key=f"del_yes_{citekey}"):
        res = delete_paper(citekey, PAPERS_DIR, DELETED_DIR)
        _move_run_time(citekey, None)
        _forget_citekey_in_session(citekey)
        st.session_state.lib_msg = (text["del_done"].format(key=citekey, path=res["pdf"]) if res["pdf"]
                                    else text["del_done_nopdf"].format(key=citekey))
        st.rerun()
    if c_no.button(text["del_no"], use_container_width=True, key=f"del_no_{citekey}"):
        st.rerun()


if _show("ingest"):
    with tab1:
        # ---------------- 1) upload + detect
        st.markdown(text["up_header"])

        def prepare_pending(items):
            """items: list of (file_name, bytes, original_path or None). Detect metadata, build rows."""
            pending, pdf_bytes, originals = [], {}, {}
            for name, data, original in items:
                digest = file_sha256(data)
                already = find_by_hash(digest)
                if already:
                    if original:  # same paper again, but now we know where it is: remember it
                        update_original_path(already, original)
                        st.info(text["up_dup_path"].format(name=name, key=already))
                    else:
                        st.warning(text["up_dup_file"].format(name=name, key=already))
                    continue
                with st.spinner(text["up_detecting"].format(name=name)):
                    meta = detect_metadata(data, gemini_key, gemini_choice)
                pdf_bytes[digest] = data
                originals[digest] = original
                pending.append({"journal": meta.get("journal", ""), "year": meta["year"],
                                "title": meta["title"], "authors": meta.get("authors", ""),
                                "citekey": "", "first_author": meta["first_author"],
                                "file": name, "doi": meta["doi"], "source": meta["source"],
                                "sha256": digest})
            assign_ids(pending)
            check_pending_dois(pending)
            st.session_state.pending = pending
            st.session_state.pending_ver = st.session_state.get("pending_ver", 0) + 1
            st.session_state.pending_bytes = pdf_bytes
            st.session_state.pending_originals = originals

        # Way A (recommended): the computer's own file window -> we know the real path, like Zalo.
        if st.button(text["up_pick"], type="primary", help=text["up_pick_help"], disabled=BUSY):
            try:
                paths = pick_files_dialog()
            except Exception as err:
                paths = []
                st.error(text["up_pick_fail"].format(err=err))
            if paths:
                prepare_pending([(Path(p).name, Path(p).read_bytes(), str(Path(p).resolve())) for p in paths])

        # Way B: browser upload (drag and drop). The browser hides the folder, so we search for it.
        with st.expander(text["up_browser"]):
            dirs_value = st.text_input(text["src_dirs"],
                                       value=os.getenv("PAPER_SOURCE_DIRS") or ";".join(default_source_dirs()),
                                       help=text["src_dirs_help"], disabled=BUSY)
            if dirs_value != os.getenv("PAPER_SOURCE_DIRS", ""):
                set_key(ENV_PATH, "PAPER_SOURCE_DIRS", dirs_value)
                os.environ["PAPER_SOURCE_DIRS"] = dirs_value
            files = st.file_uploader(text["up_label"], type=["pdf"], accept_multiple_files=True,
                                     key=f"uploader_{st.session_state.get('uploader_round', 0)}",
                                     disabled=BUSY)
            if files and st.button(text["up_detect"], disabled=BUSY):
                dirs = parse_dirs(os.getenv("PAPER_SOURCE_DIRS", ""))
                items = []
                for f in files:
                    data = f.getvalue()
                    items.append((f.name, data, find_original(f.name, len(data), file_sha256(data), dirs)))
                prepare_pending(items)

        # ---------------- 2) review + save
        if st.session_state.get("pending"):
            st.info(text["up_review"])
            edited = st.data_editor(
                st.session_state.pending,
                column_order=["doi_status", "doi", "journal", "year", "title", "authors", "citekey",
                              "first_author", "file", "source"],
                column_config={
                    "journal": st.column_config.TextColumn(text["col_journal"]),
                    "year": st.column_config.NumberColumn(text["col_year"], format="%d",
                                                          min_value=1900, max_value=2100),
                    "title": st.column_config.TextColumn(text["col_title"], width="large"),
                    "authors": st.column_config.TextColumn(text["col_authors"], width="medium"),
                    "citekey": st.column_config.TextColumn(text["col_id"]),
                    "first_author": st.column_config.TextColumn("First author (→ ID)"),
                    "file": st.column_config.TextColumn("PDF", disabled=True),
                    "source": st.column_config.TextColumn("Source", disabled=True),
                    "doi_status": st.column_config.TextColumn(text["col_doi_status"], disabled=True, width="small"),
                    "doi": st.column_config.TextColumn("DOI (10.xxxx/...)", width="medium"),
                },
                hide_index=True, width="stretch", disabled=BUSY,
                key=f"pending_editor_{st.session_state.get('pending_ver', 0)}",
            )
            # Re-check the DOIs after every edit; redraw once so the ✅/❌/⚠️ column follows the edits.
            checked = check_pending_dois([dict(r) for r in edited])
            if [(r.get("doi"), r["doi_status"]) for r in checked] != \
                    [(r.get("doi"), r.get("doi_status")) for r in st.session_state.pending]:
                st.session_state.pending = checked
                st.session_state.pending_ver = st.session_state.get("pending_ver", 0) + 1
                st.rerun()
            edited = checked
            missing = [r["file"] for r in edited if r["doi_status"] == "❌"]
            dups = [r["file"] for r in edited if r["doi_status"] == "⚠️"]
            if missing:
                st.error(text["up_doi_missing"].format(files=", ".join(missing)))
            if dups:
                st.warning(text["up_doi_dup"].format(files=", ".join(dups)))
            for msg_kind, msg in st.session_state.pop("doi_msgs", []):
                (st.success if msg_kind == "ok" else st.info)(msg)
            c1, c_find, c2, c3 = st.columns([2, 2, 2, 1])
            if c1.button(text["up_regen"], disabled=BUSY):
                assign_ids(edited)
                st.session_state.pending = edited
                st.session_state.pending_ver = st.session_state.get("pending_ver", 0) + 1
                st.rerun()
            if c_find.button(text["up_find_doi"], help=text["up_find_doi_help"], disabled=BUSY or not missing):
                msgs = []
                for row in edited:
                    if row["doi_status"] != "❌":
                        continue
                    if len((row.get("title") or "").strip()) < 10:
                        msgs.append(("info", text["up_doi_notitle"].format(file=row["file"])))
                        continue
                    found = find_doi_by_title(row["title"])
                    if not found:
                        msgs.append(("info", text["up_doi_none"].format(file=row["file"])))
                    elif found["sure"]:
                        row["doi"] = found["doi"]
                        msgs.append(("ok", text["up_doi_found"].format(file=row["file"], doi=found["doi"])))
                    else:
                        msgs.append(("info", text["up_doi_unsure"].format(file=row["file"], title=found["title"],
                                                                         sim=found["similarity"], doi=found["doi"])))
                st.session_state.pending = check_pending_dois(edited)
                st.session_state.pending_ver = st.session_state.get("pending_ver", 0) + 1
                st.session_state.doi_msgs = msgs
                st.rerun()
            if c2.button(text["up_save"], type="primary", disabled=BUSY or bool(missing or dups),
                         help=text["up_save_blocked"]):
                taken = set(existing_citekeys())
                saved = 0
                for row in edited:
                    key = (row["citekey"] or "").strip()
                    if not key or key.lower() in {t.lower() for t in taken}:
                        new = make_citekey(row["first_author"], row["year"], taken)
                        if key:
                            st.warning(text["up_dup_key"].format(key=key, new=new))
                        key = new
                    path = PAPERS_DIR / f"{key}.pdf"
                    path.write_bytes(st.session_state.pending_bytes[row["sha256"]])
                    ingest_pdf(str(path), key)
                    year = int(row["year"]) if row["year"] else None
                    manual = row["source"] + "+edited" if row["citekey"] != key else row["source"]
                    save_paper_meta(key, row["first_author"], year, row["title"] or "",
                                    openalex.normalize_doi(row["doi"]) or "", row["sha256"], manual,
                                    journal=row.get("journal") or "", authors=row.get("authors") or "",
                                    original_path=st.session_state.get("pending_originals", {}).get(row["sha256"]) or "")
                    taken.add(key)
                    saved += 1
                st.session_state.pending = []
                st.session_state.pending_bytes = {}
                st.session_state.uploader_round = st.session_state.get("uploader_round", 0) + 1
                st.success(text["up_saved"].format(n=saved))
                st.rerun()
            if c3.button(text["up_cancel"], disabled=BUSY):
                st.session_state.pending = []
                st.rerun()

        st.divider()

        # ---------------- 3) library
        st.markdown(text["lib_header"])
        papers = list_papers()
        if not papers:
            st.caption(text["lib_empty"])
        else:
            if st.session_state.get("lib_msg"):
                st.success(st.session_state.pop("lib_msg"))
            widths = [2.2, 0.7, 4, 2.6, 1.5, 0.8, 0.8, 1.1]
            headers = [text["col_journal"], text["col_year"], text["col_title"], text["col_authors"],
                       text["col_id"], text["col_extracted"], text["col_folder"], text["lib_actions"]]
            with st.container(border=True):
                for col, h in zip(st.columns(widths), headers):
                    col.markdown(f"**{h}**")
                for p in papers:
                    st.divider()
                    c = st.columns(widths, vertical_alignment="center")
                    c[0].write(p["journal"] or "—")
                    c[1].write(str(p["year"] or "—"))
                    c[2].write(p["title"] or "—")
                    c[3].write(p["authors"] or "—")
                    c[4].write(f"`{p['citekey']}`")
                    c[5].markdown("✅" if p["extracted"] else ":gray[—]")
                    if original_exists(p.get("original_path")):
                        if c[6].button("📂", key=f"open_{p['citekey']}", help=f"{text['open_tip']}: {p['original_path']}",
                                       disabled=BUSY):
                            try:
                                reveal_in_folder(p["original_path"])  # falls back to opening the file
                            except Exception as err:
                                st.error(text["open_fail"].format(err=err))
                    else:
                        c[6].button(" ", key=f"open_{p['citekey']}", icon=":material/folder_off:",
                                    disabled=True, help=text["missing_tip"])
                    b_edit, b_del = c[7].columns(2)
                    if b_edit.button("✏️", key=f"edit_{p['citekey']}", help=text["tip_edit"], disabled=BUSY):
                        edit_paper_dialog(p["citekey"])
                    if b_del.button("🗑️", key=f"del_{p['citekey']}", help=text["tip_delete"], disabled=BUSY):
                        delete_paper_dialog(p["citekey"])



# ============================================================ TAB: FIND PAPERS (step 1b)
if _show("find"):
    with tab_find:
        # ======================================================== 1b: find more papers from a DOI
        st.markdown(text["sb_header"])
        st.caption(text["sb_intro"])
        if not openalex_key:
            st.info(text["sb_need_key"])
        else:
            lib_seeds = {p["citekey"]: p for p in list_papers() if p.get("doi")}
            c_doi, c_kw = st.columns([1, 1])
            sb_lib = c_doi.selectbox(text["sb_from_lib"], [""] + sorted(lib_seeds), key="sb_lib", disabled=BUSY,
                                     format_func=lambda k: text["sb_from_lib_none"] if not k else
                                     f"{k} · {lib_seeds[k]['doi']} · {(lib_seeds[k].get('title') or '')[:50]}")
            sb_typed = c_doi.text_input(text["sb_doi"], placeholder="10.1002/smj.3569", key="sb_doi",
                                        disabled=BUSY or bool(sb_lib))
            sb_doi = lib_seeds[sb_lib]["doi"] if sb_lib else sb_typed
            sb_kw = c_kw.text_input(text["sb_keywords"], placeholder="algorithm aversion, human-AI collaboration",
                                    help=text["sb_keywords_help"], key="sb_kw", disabled=BUSY)
            c_b, c_f, c_max, c_run = st.columns([1.2, 1.2, 1, 0.6], vertical_alignment="bottom")
            sb_back = c_b.checkbox(text["sb_back"], value=True, key="sb_back", disabled=BUSY)
            sb_fwd = c_f.checkbox(text["sb_fwd"], value=True, key="sb_fwd", disabled=BUSY)
            sb_max = c_max.number_input(text["sb_max"], min_value=100, max_value=2000, value=500, step=100,
                                        help=text["sb_max_help"], key="sb_max", disabled=BUSY or not sb_fwd)
            if c_run.button(text["sb_run"], type="primary", key="sb_run",
                            disabled=BUSY or not sb_doi.strip() or not (sb_back or sb_fwd)):
                doi = openalex.normalize_doi(sb_doi)
                if not doi:
                    st.error(text["sb_bad_doi"].format(doi=sb_doi.strip()))
                else:
                    with st.spinner(text["sb_running"]):
                        try:
                            res = openalex.snowball(openalex_key, doi, backward=sb_back, forward=sb_fwd,
                                                    max_forward=int(sb_max), keywords=openalex.parse_keywords(sb_kw))
                            lib = library_dois()
                            for c in res["candidates"]:
                                c["in_library"] = bool(c["doi"]) and c["doi"] in lib
                            st.session_state.sb_result = res
                            st.session_state.sb_picked = set()
                        except openalex.OpenAlexError as e:
                            msg = {"bad_key": text["sb_err_bad_key"], "budget": text["sb_err_budget"],
                                   "not_found": text["sb_err_not_found"].format(doi=doi),
                                   "network": text["sb_err_network"].format(err=e.detail)}
                            st.error(msg.get(e.code, text["sb_err_other"].format(err=str(e)[:300])))
                        except Exception as e:  # unexpected answer shape etc.: show it, do not crash
                            st.error(text["sb_err_other"].format(err=str(e)[:300]))
                    fetch_openalex_budget.clear()  # show the new budget in the sidebar (ui/api_settings.py)

            res = st.session_state.get("sb_result")
            if res:
                seed = res["seed"]
                st.markdown(text["sb_seed"].format(title=seed["title"], year=seed["year"] or "?",
                                                   journal=seed["journal"] or "?", cites=seed["cited_by_count"]))
                st.caption(text["sb_stats"].format(refs=res["refs_total"], citing=res["citing_total"],
                                                   fetched=sum(c["direction"] != "backward" for c in res["candidates"]),
                                                   calls=res["calls"], cost=f"{res['cost_usd']:.4f}"))
                cands = res["candidates"]
                years = [c["year"] for c in cands if isinstance(c.get("year"), int)]
                f1, f2, f3, f4 = st.columns([1, 1.4, 1, 1.2])
                f_dir = f1.selectbox(text["sb_f_dir"], ["all", "backward", "forward"], key="sb_f_dir",
                                     format_func=lambda d: text[f"sb_dir_{d}"])
                if years and min(years) < max(years):
                    f_year = f2.slider(text["sb_f_year"], min(years), max(years), (min(years), max(years)), key="sb_f_year")
                else:
                    f_year = (min(years), max(years)) if years else (0, 9999)
                f_min = f3.slider(text["sb_f_min"], 0, 100, 0, step=5, key="sb_f_min", help=text["sb_score_help"])
                f_oa = f4.checkbox(text["sb_f_oa"], key="sb_f_oa")
                f_new = f4.checkbox(text["sb_f_new"], key="sb_f_new")

                def keep(c):
                    if f_dir != "all" and c["direction"] not in (f_dir, "both"):
                        return False
                    if isinstance(c.get("year"), int) and not (f_year[0] <= c["year"] <= f_year[1]):
                        return False
                    return (c["score"] >= f_min and (not f_oa or c["oa_pdf_url"])
                            and (not f_new or not c["in_library"]))

                shown = [c for c in cands if keep(c)]
                st.caption(text["sb_shown"].format(n=len(shown), total=len(cands)))
                picked = st.session_state.setdefault("sb_picked", set())
                arrow = {"backward": "↩", "forward": "↪", "both": "↩↪"}
                sb_df = pd.DataFrame([{
                    "pick": c["openalex_id"] in picked, "score": c["score"], "direction": arrow.get(c["direction"], ""),
                    "title": c["title"], "year": c["year"], "journal": c["journal"], "cited_by_count": c["cited_by_count"],
                    "work_type": c["work_type"], "matched": c["matched"], "in_library": "📥" if c["in_library"] else "",
                    "doi": f"https://doi.org/{c['doi']}" if c["doi"] else None, "pdf": c["oa_pdf_url"] or None,
                } for c in shown], index=[c["openalex_id"] for c in shown])
                if not sb_df.empty:
                    cfg = st.column_config
                    # the key changes with the filters, so ticks are never applied to the wrong rows;
                    # ticks are kept in session_state (sb_picked) across filter changes
                    sig = f"{f_dir}_{f_year}_{f_min}_{f_oa}_{f_new}_{st.session_state.get('sb_ver', 0)}"
                    sb_edit = st.data_editor(
                        sb_df, key=f"sb_editor_{sig}", hide_index=True, width="stretch",
                        height=min(420, 38 + 35 * len(sb_df)),
                        disabled=True if BUSY else [c for c in sb_df.columns if c != "pick"],
                        column_config={
                            "pick": cfg.CheckboxColumn(text["sb_c_pick"], width="small"),
                            "score": cfg.ProgressColumn(text["sb_c_score"], min_value=0, max_value=100, format="%.0f",
                                                        help=text["sb_score_help"], width="small"),
                            "direction": cfg.TextColumn(text["sb_c_dir"], width="small"),
                            "title": cfg.TextColumn(text["sb_c_title"], width="large"),
                            "year": cfg.NumberColumn(text["sb_c_year"], format="%d", width="small"),
                            "journal": cfg.TextColumn(text["sb_c_journal"]),
                            "cited_by_count": cfg.NumberColumn(text["sb_c_cites"], width="small"),
                            "work_type": cfg.TextColumn(text["sb_c_type"], width="small"),
                            "matched": cfg.TextColumn(text["sb_c_matched"]),
                            "in_library": cfg.TextColumn(text["sb_c_lib"], width="small"),
                            "doi": cfg.LinkColumn(text["sb_c_doi"], display_text="🔗 DOI", width="small"),
                            "pdf": cfg.LinkColumn(text["sb_c_pdf"], display_text="📄 PDF", width="small"),
                        })
                    for oid, val in sb_edit["pick"].items():
                        (picked.add if val else picked.discard)(oid)
                if st.button(text["sb_save"], key="sb_save", disabled=BUSY):
                    rows = [c for c in cands if c["openalex_id"] in picked]
                    if not rows:
                        st.warning(text["sb_none_picked"])
                    else:
                        new = save_candidates(rows, seed_doi=seed["doi"] or "")
                        st.session_state.sb_msg = text["sb_saved"].format(new=new, n=len(rows))
                        st.session_state.sb_picked = set()
                        st.session_state.sb_ver = st.session_state.get("sb_ver", 0) + 1
                        st.rerun()
            if st.session_state.get("sb_msg"):
                st.success(st.session_state.pop("sb_msg"))

        # ======================================================== 1b: reading list
        st.markdown(text["tr_header"])
        tr_rows = list_candidates()
        if not tr_rows:
            st.caption(text["tr_empty"])
        else:
            st.caption(text["tr_summary"].format(n=len(tr_rows), lib=sum(r["in_library"] for r in tr_rows),
                                                 pdf=sum(bool(r["oa_pdf_url"]) for r in tr_rows)))
            st.caption(text["tr_hint"])
            tr_df = pd.DataFrame([{
                "delete": False, "status": text["tr_in_lib"] if r["in_library"] else text["tr_to_read"],
                "score": r["score"], "title": r["title"], "year": r["year"], "journal": r["journal"],
                "cited_by_count": r["cited_by_count"],
                "doi": f"https://doi.org/{r['doi']}" if r["doi"] else None, "pdf": r["oa_pdf_url"] or None,
                "seed_doi": r["seed_doi"],
            } for r in tr_rows], index=[r["openalex_id"] for r in tr_rows])
            cfg = st.column_config
            tr_edit = st.data_editor(
                tr_df, key=f"tr_editor_{st.session_state.get('tr_ver', 0)}", hide_index=True, width="stretch",
                disabled=True if BUSY else [c for c in tr_df.columns if c != "delete"],
                column_config={
                    "delete": cfg.CheckboxColumn(text["tr_c_del"], width="small"),
                    "status": cfg.TextColumn(text["tr_c_status"], width="small"),
                    "score": cfg.ProgressColumn(text["sb_c_score"], min_value=0, max_value=100, format="%.0f", width="small"),
                    "title": cfg.TextColumn(text["sb_c_title"], width="large"),
                    "year": cfg.NumberColumn(text["sb_c_year"], format="%d", width="small"),
                    "journal": cfg.TextColumn(text["sb_c_journal"]),
                    "cited_by_count": cfg.NumberColumn(text["sb_c_cites"], width="small"),
                    "doi": cfg.LinkColumn(text["sb_c_doi"], display_text="🔗 DOI", width="small"),
                    "pdf": cfg.LinkColumn(text["sb_c_pdf"], display_text="📄 PDF", width="small"),
                    "seed_doi": cfg.TextColumn(text["tr_c_seed"]),
                })
            c_del, c_csv = st.columns([1, 1])
            to_delete = [oid for oid, v in tr_edit["delete"].items() if v]
            if c_del.button(text["tr_delete"], key="tr_delete", disabled=BUSY or not to_delete):
                n = delete_candidates(to_delete)
                st.session_state.tr_msg = text["tr_deleted"].format(n=n)
                st.session_state.tr_ver = st.session_state.get("tr_ver", 0) + 1
                st.rerun()
            csv_cols = ["openalex_id", "doi", "title", "year", "journal", "cited_by_count", "work_type",
                        "direction", "seed_doi", "score", "oa_pdf_url", "oa_url", "in_library", "added_at"]
            c_csv.download_button(text["tr_csv"], pd.DataFrame(tr_rows)[csv_cols].to_csv(index=False).encode("utf-8-sig"),
                                  file_name="reading_list.csv", mime="text/csv", key="tr_csv")
            if st.session_state.get("tr_msg"):
                st.success(st.session_state.pop("tr_msg"))

# ============================================================ TAB: ANALYZE PAPER
STAGES = [("pg_prepare", 0, 5), ("pg_extract", 5, 90), ("pg_save", 90, 100)]


def run_analysis_worker(q, citekey, openrouter_choice, gemini_choice):
    """Runs in a background thread. It must NOT call st.*; it only sends messages to the queue.
    (Variable normalization is no longer started from here: it has its own tab.)"""
    try:
        q.put(("stage", 1))
        extracted = extract_paper_data(
            citekey,
            openrouter_models=openrouter_choice,
            gemini_models=gemini_choice,
            on_status=lambda code, params: q.put(("event", code, params)),
        )
        q.put(("stage", 2))
        q.put(("event", "saving", {}))
        mark_extracted(citekey, extracted.model_dump_json())  # also refreshes the relationships table
        checks = [r.get("verify_status") for r in list_relationships(citekey)]
        q.put(("event", "verified", {"ok": checks.count("VERIFIED"), "fixed": checks.count("PAGE_FIXED"),
                                     "bad": checks.count("UNVERIFIED")}))
    except Exception as e:
        q.put(("error", e))
        return
    q.put(("result", extracted))


RUN_TIMES_PATH = Path("data") / "run_times.json"  # last analysis duration per paper


def load_run_times() -> Dict[str, float]:
    try:
        return json.loads(RUN_TIMES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_run_time(citekey: str, seconds: float) -> None:
    times = load_run_times()
    times[citekey] = round(seconds)
    try:
        RUN_TIMES_PATH.write_text(json.dumps(times, indent=2), encoding="utf-8")
    except OSError:
        pass


def fmt_duration(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"


WARN_EVENTS = {"attempt_failed", "daily_quota", "switch", "no_json_mode", "llm_switch"}


def event_line(code: str, params: dict) -> str:
    """Translate one progress event into the current language."""
    template = text.get(f"ev_{code}")
    if not template:
        return f"{code}: {params}"
    try:
        return template.format(**params)
    except (KeyError, ValueError, IndexError):
        return f"{template} {params}"


def render_log(log, running: bool) -> str:
    """Steps as Markdown lines: ✅ done, ⚠️ problem, ⏳ the step in progress."""
    lines = []
    for i, (code, params) in enumerate(log):
        last = i == len(log) - 1
        icon = "⚠️" if code in WARN_EVENTS else ("⏳" if running and last else "✅")
        lines.append(f"{icon} {event_line(code, params)}")
    return "  \n".join(lines)


def start_analysis(citekey, n_pages):
    """Start the background worker and remember it in session_state (survives reruns)."""
    q = queue.Queue()
    worker = threading.Thread(target=run_analysis_worker, daemon=True,
                              args=(q, citekey, openrouter_choice, gemini_choice))
    worker.start()
    st.session_state.job = {"thread": worker, "queue": q, "citekey": citekey, "n_pages": n_pages,
                            "stage": 0, "stage_started": time.time(), "started_at": time.time(),
                            "log": [], "stream_rels": 0,
                            "expected_rels": count_relationships().get(citekey, 0),
                            "prev_secs": load_run_times().get(citekey)}
    st.session_state.pop("last_outcome", None)


def ai_flow_view(job, box, last=None):
    """FB-31 / FB-32: the steps of the running AI job as a small diagram, the running step
    highlighted (core/ai_flow.py). Drawn again only when the step changes."""
    from core.ai_flow import FLOWS, current_node, flow_dot, flow_of
    flow = flow_of(job)
    running, done = current_node(flow, [c for c, _ in job["log"]])
    state = (running, tuple(done))
    if state == last:
        return last
    labels = {n: text.get(f"flow_{flow}_{n}", n) for n, _ in FLOWS[flow]}
    with box.container():
        st.caption(text["flow_title"])
        st.graphviz_chart(flow_dot(flow, labels, running, done))
    return state


def follow_analysis(job):
    """Show the progress of the running job until it ends.
    Safe after any rerun: it only reads the job's queue, it never starts a second call."""
    timer_box = st.empty()
    bar = st.progress(0, text=text["pg_prepare"])
    flow_box = st.empty()
    flow_state = ai_flow_view(job, flow_box)
    status_box = st.empty()
    if job["log"]:
        status_box.markdown(render_log(job["log"], running=True))
    # Rough time guesses (seconds) used to move the bar when no live count is available.
    expected = {1: job.get("prev_secs") or (60 + 3 * job["n_pages"]), 2: 1}
    outcome = None
    while outcome is None:
        try:
            msg = job["queue"].get(timeout=0.3)
            if msg[0] == "stage":
                job["stage"], job["stage_started"] = msg[1], time.time()
            elif msg[0] == "event":
                _, code, params = msg
                if code == "stream":
                    job["stream_rels"] = params.get("rels", 0)
                    if job["log"] and job["log"][-1][0] == "stream":
                        job["log"][-1] = (code, params)  # update the live line in place
                    else:
                        job["log"].append((code, params))
                else:
                    job["log"].append((code, params))
                status_box.markdown(render_log(job["log"], running=True))
                flow_state = ai_flow_view(job, flow_box, flow_state)
            elif msg[0] == "result":
                extracted = msg[1]  # extraction already saved by the worker
                outcome = {"ok": True, "n": len(extracted.tested_relationships)}
            elif msg[0] == "error":
                outcome = {"ok": False, "error": str(msg[1])}
        except queue.Empty:
            if not job["thread"].is_alive() and job["queue"].empty():
                outcome = {"ok": False, "error": "The analysis stopped unexpectedly."}
        if outcome is None:
            elapsed = time.time() - job["started_at"]
            prev = text["timer_prev"].format(prev=fmt_duration(job["prev_secs"])) if job.get("prev_secs") else ""
            timer_box.markdown(text["timer"].format(elapsed=fmt_duration(elapsed)) + prev)
            name, lo, hi = STAGES[job["stage"]]
            if job["stage"] == 1 and job["stream_rels"] and job["expected_rels"]:
                frac = job["stream_rels"] / job["expected_rels"]  # real progress while streaming
            else:  # one long call: estimate from elapsed time (never reaches 100% before the end)
                frac = 1 - math.exp(-(time.time() - job["stage_started"]) / expected.get(job["stage"], 5))
            pct = int(lo + (hi - lo) * min(frac, 0.95))
            bar.progress(pct, text=f"{text[name]}… {pct}%")

    elapsed = time.time() - job["started_at"]
    if outcome["ok"]:
        save_run_time(job["citekey"], elapsed)
    outcome.update(citekey=job["citekey"], log=job["log"], elapsed=elapsed)
    st.session_state.last_outcome = outcome
    st.session_state.job = None
    st.rerun()  # redraw the page with every button unlocked


# ---- AI jobs of the normalization tab (same pattern as the analysis: thread + queue + BUSY)
# run_norm_worker: core/norm_jobs.py (shared with the Normalize screen of streamlit_app.py)


def start_norm(kind, items, dictionary):
    q = queue.Queue()
    worker = threading.Thread(target=run_norm_worker, daemon=True,
                              args=(q, kind, items, dictionary, openrouter_choice, gemini_choice))
    worker.start()
    st.session_state.job = {"kind": kind, "thread": worker, "queue": q, "started_at": time.time(),
                            "lot": 0, "lots": 1, "lot_started": time.time(), "log": []}


def follow_norm(job):
    """Progress of a normalization AI job until it ends, then unlock the page."""
    timer_box = st.empty()
    bar = st.progress(0, text=text["nm_pg_prepare"])
    flow_box = st.empty()
    flow_state = ai_flow_view(job, flow_box)
    status_box = st.empty()
    if job["log"]:
        status_box.markdown(render_log(job["log"], running=True))
    outcome = None
    while outcome is None:
        try:
            msg = job["queue"].get(timeout=0.3)
            if msg[0] == "batch":
                job["lot"], job["lots"], job["lot_started"] = msg[1], msg[2], time.time()
            elif msg[0] == "event":
                job["log"].append((msg[1], msg[2]))
                status_box.markdown(render_log(job["log"], running=True))
                flow_state = ai_flow_view(job, flow_box, flow_state)
            elif msg[0] == "result":
                outcome = {"ok": True, **msg[1]}
            elif msg[0] == "error":
                outcome = {"ok": False, "error": str(msg[1])}
        except queue.Empty:
            if not job["thread"].is_alive() and job["queue"].empty():
                outcome = {"ok": False, "error": text["nm_stopped"]}
        if outcome is None:
            timer_box.markdown(text["timer"].format(elapsed=fmt_duration(time.time() - job["started_at"])))
            if job["lot"]:
                inside = 1 - math.exp(-(time.time() - job["lot_started"]) / 60)   # one call ~ a minute
                pct = int(100 * min(((job["lot"] - 1) + 0.95 * inside) / job["lots"], 0.95))
                bar.progress(pct, text=f"{text['nm_pg'].format(lot=job['lot'], lots=job['lots'])}… {pct}%")
    if outcome["ok"] and job["kind"] == "norm":
        msgs = [("success", text["nm_suggested"].format(n=outcome["n"], total=outcome["total"], used=outcome["used"]))]
    elif outcome["ok"]:
        msgs = [("success", text["fm_suggested"].format(n=outcome["n"], total=outcome["total"],
                                                        merges=outcome["merges"], used=outcome["used"]))]
    else:
        msgs = [("error", text["nm_failed" if job["kind"] == "norm" else "fm_failed"].format(err=outcome["error"][:400]))]
    st.session_state.nm_msgs = msgs
    st.session_state.nm_ver = st.session_state.get("nm_ver", 0) + 1
    st.session_state.job = None
    st.rerun()  # redraw the page with every button unlocked


# ---- the gap agent (step 6b): same pattern, one job per question or per reviewer decision
def run_agent_worker(q, op, thread_id, payload, level, openrouter_choice, gemini_choice, openalex_key):
    """Background thread. op = 'start' (payload = question), 'resume' (payload = answer),
    'model' (payload = {gap_id, pair, extra, drop}) or 'model_resume' (payload = answer).
    The checkpoint file keeps the state, so each job opens it and closes it again."""
    from contextlib import closing

    from core import agent
    from core.gaps import load_inputs
    from core.llm import ask_json

    def status(code, params):
        q.put(("event", code, params))

    def ask(prompt, schema):
        return ask_json(prompt, schema, openrouter_models=openrouter_choice, gemini_models=gemini_choice,
                        on_status=status)[0]
    try:
        if op.startswith("model"):
            from core import research_model
            saver = research_model.open_checkpointer()
            with closing(saver.conn):
                graph = research_model.build_model_graph(ask, saver, on_status=status)
                if op == "model":
                    research_model.start(graph, payload["gap_id"], thread_id, payload["pair"],
                                         payload.get("extra"), payload.get("drop"))
                else:
                    research_model.resume(graph, thread_id, payload)
            q.put(("result", {}))
            return
        saver = agent.open_checkpointer()
        with closing(saver.conn):
            inputs = lambda: load_inputs(families=family_map() if level == "family" else None)  # noqa: E731
            # FB-19 (B4): no automatic critic rewrite loop; the reviewer runs a one-click OpenAlex check
            # on the card (quick_openalex_check). make_critic stays available in core/novelty.py.
            graph = agent.build_agent(ask, saver, inputs=inputs, on_status=status)
            if op == "start":
                agent.start(graph, payload, thread_id)
            else:
                agent.resume(graph, thread_id, payload)
    except Exception as e:  # noqa: BLE001 - shown to the user
        q.put(("error", e))
        return
    q.put(("result", {}))


def start_agent(op, thread_id, payload, level="construct"):
    q = queue.Queue()
    worker = threading.Thread(target=run_agent_worker, daemon=True,
                              args=(q, op, thread_id, payload, level, openrouter_choice, gemini_choice, openalex_key))
    worker.start()
    st.session_state.job = {"kind": "agent", "op": op, "thread": worker, "queue": q, "started_at": time.time(),
                            "log": []}


def follow_agent(job):
    """Progress of an agent job until it ends, then unlock the page."""
    timer_box, flow_box, status_box = st.empty(), st.empty(), st.empty()
    flow_state = ai_flow_view(job, flow_box)
    if job["log"]:
        status_box.markdown(render_log(job["log"], running=True))
    outcome = None
    while outcome is None:
        try:
            msg = job["queue"].get(timeout=0.3)
            if msg[0] == "event":
                job["log"].append((msg[1], msg[2]))
                status_box.markdown(render_log(job["log"], running=True))
                flow_state = ai_flow_view(job, flow_box, flow_state)
            else:
                outcome = str(msg[1]) if msg[0] == "error" else ""
        except queue.Empty:
            if not job["thread"].is_alive() and job["queue"].empty():
                outcome = text["ag_stopped"]
        timer_box.markdown(text["timer"].format(elapsed=fmt_duration(time.time() - job["started_at"])))
    if outcome:
        st.session_state.ag_error = outcome[:400]
    st.session_state.job = None
    st.rerun()  # redraw the page with every button unlocked


def ask_agent_about(question, level):
    """Callback of the gap-map button: fill in the question and open the chat tab (no AI call yet)."""
    st.session_state.ag_q = question
    st.session_state.ag_level = level
    st.session_state.ag_thread = None
    if EMBED:   # a callback cannot switch pages: streamlit_app.py opens Gaps > Gap chat on the next run
        st.session_state["_pending_nav"] = {"page": "gaps", "views": {"v2_gapwork_view": "chat"}}
    else:
        st.session_state.main_tab = text["tab_chat"]


def ag_card_meta(card):
    return text["ag_meta"].format(t=card["gap_type"], name=text.get(f"ag_type_{card['gap_type']}", ""),
                                  s=text.get(f"ag_str_{card['strength']}", card["strength"]),
                                  nov=text.get(f"ag_nov_{card['novelty_label']}", card["novelty_label"]))


def show_novelty(card, thread_id):
    """What the critic checked (how many abstracts, which day) and the close papers it found."""
    nov = card.get("novelty") or {}
    reason = nov.get("reason") or ""
    if reason.startswith("openalex_"):
        st.caption(text["ag_nov_why_openalex"].format(code=reason[len("openalex_"):]))
    elif reason:
        st.caption(text[f"ag_nov_why_{reason}"])
    if nov.get("n_read"):
        st.caption(text["ag_nov_basis"].format(n=nov["n_read"], found=nov["n_found"], date=nov["searched_on"]))
    if nov.get("queries"):
        st.caption(text["ag_nov_queries"].format(q=" | ".join(nov["queries"])))
    related = card.get("related_papers") or []
    if related:
        with st.expander(text["ag_related"].format(n=len(related))):
            st.dataframe(pd.DataFrame([{
                text["ag_f_title"]: p["title"], text["ag_c_year"]: p["year"],
                text["ag_c_verdict"]: text[f"ag_verdict_{p['verdict']}"], text["ag_c_why"]: p["why"],
                text["ag_c_doi"]: f"https://doi.org/{p['doi']}" if p["doi"] else ""} for p in related]),
                hide_index=True, width="stretch", column_config={text["ag_c_doi"]: st.column_config.LinkColumn()})
            if st.button(text["ag_save_related"], key=f"ag_related_{thread_id}_{card['gap_id']}", disabled=BUSY):
                n_new = save_candidates([{**p, "direction": "novelty"} for p in related], "")
                st.success(text["ag_related_saved"].format(n=n_new))


def show_pack(card):
    """FB-15: what the library holds on X -> Y, direct / mediated / moderated counted apart."""
    pack = card.get("evidence_pack") or {}
    c = pack.get("counts") or {}
    if not pack:
        return
    st.caption(text["pack_line"].format(d=c.get("direct", 0), m=c.get("mediated", 0), w=c.get("moderated", 0),
                                        p=len(pack.get("papers") or [])))
    rows = []
    for key in ("direct", "mediated", "moderated"):
        for i in pack.get(key) or []:
            via = i.get("mediator") or ", ".join(i.get("moderators") or [])
            rows.append({text["pack_c_role"]: text["pack_role_" + key], text["ag_c_paper"]: i.get("citekey"),
                         text["ag_c_page"]: i.get("page"), text["pack_c_sign"]: i.get("sign"),
                         text["pack_c_via"]: via, text["ag_c_quote"]: i.get("quote")})
    if rows:
        with st.expander(text["pack_title"].format(n=len(rows))):
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def quick_openalex_check(card, thread_id):
    """FB-19 / B4: one click lists the top 5 OpenAlex works for the card (no LLM); FB-33 ranking badges."""
    from core.journal_rank import badge_codes
    key = f"ag_qc_{thread_id}_{card['gap_id']}"
    if st.button(text["qc_btn"], key=f"{key}_btn", disabled=BUSY, help=text["qc_help"]):
        from core.novelty import quick_check
        from core.openalex import Client
        from core.scope import scope_words
        api_key = os.getenv("OPENALEX_API_KEY")
        client = Client(api_key) if api_key else None
        st.session_state[key] = quick_check(card, client, library_dois(), scope_words())
    res = st.session_state.get(key)
    if not res:
        return
    if res["reason"]:
        st.caption(text["qc_reason"].format(code=res["reason"]))
        return
    st.caption(text["qc_meta"].format(n=len(res["hits"]), q=res["query"], s=res["seconds"]))
    for h in res["hits"]:
        badges = " ".join(f"`{b}`" for b in badge_codes(h.get("rank") or {})) or text["qc_rank_unknown"]
        doi = f" · [DOI](https://doi.org/{h['doi']})" if h.get("doi") else ""
        st.markdown(f"- **{h['title']}** ({h.get('year') or '?'}) · *{h.get('journal') or '?'}* · {badges}{doi}")
        if h.get("abstract"):
            st.caption(h["abstract"][:400] + ("…" if len(h["abstract"]) > 400 else ""))
    st.caption(text["qc_sources"])


def n_papers_used() -> int:
    """Papers whose approved rows feed the gap finders (FB-53 'not supported' papers left out)."""
    try:
        from core.support import excluded_citekeys
        excluded = excluded_citekeys()
    except Exception:  # noqa: BLE001
        excluded = set()
    return len({r["citekey"] for r in approved_relationships() if r["citekey"] not in excluded})


def show_agent_run(run, thread_id):
    """One question: messages, the card waiting for the reviewer, and the cards already decided."""
    if run["outcome"] == "not_found":
        st.info(text["ag_not_found"])
    if run["route"].get("unsupported"):
        st.info(text["ag_unsupported"].format(types=", ".join(str(t) for t in run["route"]["unsupported"])))
    if run["outcome"] == "llm_unavailable":
        st.warning(text["ag_llm_down"])
    if run["skipped"]:
        st.caption(text["ag_skipped"].format(n=len(run["skipped"])))
    waiting = run["pending"]
    if waiting and waiting["kind"] == "clarify":
        st.info(text["ag_clarify"])
        with st.form(key=f"ag_clarify_{thread_id}"):
            extra = st.text_input(text["ag_clarify_input"], key=f"ag_extra_{thread_id}")
            if st.form_submit_button(text["ag_clarify_send"], key=f"ag_clarify_go_{thread_id}", disabled=BUSY):
                start_agent("resume", thread_id, {"text": extra}, st.session_state.get("ag_level", "construct"))
                st.rerun()
    elif waiting:
        card = waiting["card"]
        shown = [c for c in run["cards"] if c["status"] != "rejected"]
        with st.container(border=True, key="ag_card"):
            st.markdown(f"**{text['ag_card_of'].format(i=shown.index(card) + 1, n=len(shown))}**"
                        + (f" · {card['x']}" if card["x"] else "") + (f" → {card['y']}" if card["y"] else ""))
            st.caption(ag_card_meta(card))
            # FB-60 (redesign step 8): a gap is a claim about the papers of this library only
            st.markdown(f"**{text['gp_in_your_n'].format(n=n_papers_used())}**")
            show_novelty(card, thread_id)
            show_pack(card)
            quick_openalex_check(card, thread_id)
            edits = {}
            for name, height in (("title", None), ("description", 140), ("research_question", 80)):
                field = st.text_input if height is None else st.text_area
                edits[name] = field(text[f"ag_f_{name}"], value=card[name], disabled=BUSY,
                                    key=f"ag_{name}_{thread_id}_{card['gap_id']}",
                                    **({} if height is None else {"height": height}))
            with st.expander(text["ag_citations"].format(n=len(card["citations"])), expanded=True):
                st.dataframe(pd.DataFrame([{text["ag_c_paper"]: c["citekey"], text["ag_c_page"]: c["page"],
                                            text["ag_c_quote"]: c["quote"]} for c in card["citations"]]),
                             hide_index=True, width="stretch")
            row = st.container(horizontal=True)
            ok = row.button(text["ag_approve"], key="ag_approve", type="primary", disabled=BUSY,
                            help=text["ag_approve_help"])
            no = row.button(text["ag_reject"], key="ag_reject", disabled=BUSY)
            if ok and any(not v.strip() for v in edits.values()):
                st.error(text["ag_empty_field"])
            elif ok or no:
                changed = any(edits[k].strip() != card[k] for k in edits)
                decision = "reject" if no else ("edit" if changed else "approve")
                start_agent("resume", thread_id, {"decision": decision, "gap_id": card["gap_id"], "card": edits},
                            st.session_state.get("ag_level", "construct"))
                st.rerun()
    elif run["cards"]:
        st.success(text["ag_done"])
    for c in run["cards"]:
        if c["status"] != "pending":
            st.markdown(f"{text['ag_st_' + c['status']]} · {c['title']}")


def show_model(model):
    """The parts of a research model that nobody edits: diagram, measures, theories, methods."""
    st.graphviz_chart(model["dot"], alt=text["rm_diagram_alt"])
    lab = model_labels()
    st.markdown(f"**{text['rm_measures']}**")
    st.caption(text["rm_page_note"])
    st.dataframe(pd.DataFrame(
        [{lab["construct"]: r["construct"], lab["variable"]: r["variable"], lab["measure"]: r["measure"],
          lab["paper"]: r["citekey"], lab["page"]: str(r["page"])} for r in model["measures"]]
        + [{lab["construct"]: c, lab["variable"]: "", lab["measure"]: text["rm_no_measure"], lab["paper"]: "",
            lab["page"]: ""} for c in model["no_measure"]]), hide_index=True, width="stretch")
    if model["theories"]:
        st.markdown(f"**{text['rm_theories']}:** "
                    + "; ".join(f"{r['theory']} ({', '.join(r['papers'])})" for r in model["theories"]))
    if model["methods"]:
        st.markdown(f"**{text['rm_methods']}:** "
                    + "; ".join(f"{r['method']} ({', '.join(r['papers'])})" for r in model["methods"]))


def model_labels():
    """Words for the exported files (core/research_model.py holds no UI text)."""
    return {"model": text["rm_model"], "hypotheses": text["rm_hyps"], "measures": text["rm_measures"],
            "theories": text["rm_theories"], "methods": text["rm_methods"], "citations": text["rm_citations"],
            "id": text["rm_c_id"], "text": text["rm_c_text"], "theory": text["rm_c_theory"],
            "construct": text["rm_c_construct"], "variable": text["rm_c_variable"], "measure": text["rm_c_measure"],
            "paper": text["ag_c_paper"], "page": text["ag_c_page"], "quote": text["ag_c_quote"],
            "method": text["rm_c_method"], "n_tests": text["rm_c_n"], "title": text["ag_f_title"],
            "question": text["ag_f_research_question"], "no_measure": text["rm_no_measure"],
            "note": text["rm_note"], "note_label": text["rm_note_label"], "support": text["rm_c_support"],
            "query": text["rm_c_query"], "st_tested": text["rm_st_tested"], "st_legs_only": text["rm_st_legs_only"],
            "st_needs_citation": text["rm_st_needs_citation"]}


def show_support(h, key, can_search=False):
    """Library evidence of one hypothesis (batch 2, FB-08); for a path without papers: the search
    query and, with an OpenAlex key, a direct search. Models saved before batch 2 have no support."""
    sup = h.get("support")
    if not sup:
        return
    if sup["status"] == "tested":
        st.caption(text["rm_support"].format(n=sup["n_papers"], papers=", ".join(sup["papers"]), pos=sup["pos"],
                                             neg=sup["neg"], ns=sup["ns"]))
    elif sup["status"] == "legs_only":
        st.caption(text["rm_legs"].format(papers=", ".join(sup["papers"])))
    if sup.get("theories"):
        st.caption(text["rm_support_theory"].format(t="; ".join(sup["theories"])))
    if sup["status"] == "tested" or not h.get("search_query"):
        return
    if sup["status"] == "needs_citation":
        st.warning(text["rm_needs_cite"], icon="⚠️")
    st.caption(text["rm_query"])
    st.code(h["search_query"], language=None)
    if not can_search:
        return
    if not openalex_key:
        st.caption(text["rm_oa_nokey"])
        return
    found_key = f"{key}_oa"
    if st.button(text["rm_oa_btn"], key=f"{key}_oa_btn", disabled=BUSY):
        try:
            st.session_state[found_key] = openalex.search_works(openalex.Client(openalex_key), h["search_query"],
                                                                known_dois=library_dois())
        except openalex.OpenAlexError as e:
            st.session_state[found_key] = None
            st.error(text["rm_oa_err"].format(e=e.code))
    found = st.session_state.get(found_key)
    if found is not None and found_key in st.session_state:
        if not found:
            st.caption(text["rm_oa_none"])
        else:
            st.caption(text["rm_oa_found"].format(n=len(found)))
            for c in found:
                link = f"https://doi.org/{c['doi']}" if c["doi"] else c["oa_url"]
                title = f"[{c['title']}]({link})" if link else c["title"]
                st.markdown(f"- {title} ({c['year'] or '?'}) · {c['journal'] or '-'} · {c['cited_by_count']}×")


def suggestion_label(sug):
    e = sug["edge"]
    return (text["rm_sug_" + sug["kind"]].format(name=sug["name"], x=e["x"], y=e["y"])
            + " · " + text["rm_sug_papers"].format(n=sug["n_papers"]))


def show_model_edit(run, rm_thread):
    """Add library suggestions / drop hypotheses, then build the model again (a new thread)."""
    model = run["model"]
    with st.expander(text["rm_edit"]):
        st.caption(text["rm_edit_help"])
        sugs = model.get("suggestions") or []
        add = []
        if sugs:
            add = st.multiselect(text["rm_add"], list(range(len(sugs))), key=f"rm_add_{rm_thread}", disabled=BUSY,
                                 format_func=lambda i: suggestion_label(sugs[i]))
        else:
            st.caption(text["rm_no_suggest"])
        hyps = {h["id"]: h for h in model["hypotheses"]}
        drop = st.multiselect(text["rm_drop"], list(hyps), key=f"rm_drop_{rm_thread}", disabled=BUSY,
                              format_func=lambda i: f"{i}: {hyps[i]['x']} → {hyps[i]['y']}"
                              + (f" ({hyps[i]['via']})" if hyps[i].get("via") else ""))
        if st.button(text["rm_rebuild"], key=f"rm_rebuild_{rm_thread}", disabled=BUSY):
            from core.research_model import edge_key
            if not add and not drop:
                st.warning(text["rm_no_change"])
                return
            extra = list(run.get("extra") or []) + [sugs[i]["edge"] for i in add]
            dropped = list(run.get("drop") or []) + [edge_key(hyps[i]) for i in drop]
            new = f"m-{time.time_ns()}"
            st.session_state.rm_thread, st.session_state.rm_view = new, None
            start_agent("model", new, {"gap_id": run["gap_id"], "pair": run.get("pair") or {}, "extra": extra,
                                       "drop": dropped})
            st.rerun()


def show_model_section(saved_gaps):
    """Build a research model from an approved gap, review it, download it (step 6d)."""
    from core import research_model as rmod
    st.divider()
    st.markdown(text["rm_header"])
    st.caption(text["rm_intro"])
    by_id = {g["gap_id"]: g for g in saved_gaps}
    run = st.session_state.get("rm_view") if BUSY else None
    rm_thread = st.session_state.get("rm_thread")
    if rmod.checkpoint_path().exists() and not BUSY:
        saver = rmod.open_checkpointer()
        try:
            graph = rmod.build_model_graph(None, saver)   # reading only: no LLM is called
            rm_thread = rm_thread or next(iter(rmod.pending_models(graph)), None)
            run = rmod.result(graph, rm_thread) if rm_thread else None
        finally:
            saver.conn.close()
    st.session_state.rm_view = run
    if run and run["pending"]:
        model = run["model"]
        with st.container(border=True, key="rm_card"):
            st.markdown(f"**{model['title']}**")
            st.caption(text["rm_note"])
            st.markdown(f"**{text['rm_hyps']}**")
            texts = {}
            for h in model["hypotheses"]:
                texts[h["id"]] = st.text_area(h["id"], value=h["text"], height=80, disabled=BUSY,
                                              key=f"rm_{h['id']}_{rm_thread}")
                if h["theory"]:
                    st.caption(text["rm_theory"].format(t=h["theory"]))
                if h["source"] == "template":
                    st.caption(text["rm_template"])
                show_support(h, f"rm_sup_{rm_thread}_{h['id']}", can_search=True)
            show_model(model)
            show_model_edit(run, rm_thread)
            row = st.container(horizontal=True)
            ok = row.button(text["rm_approve"], key="rm_approve", type="primary", disabled=BUSY)
            no = row.button(text["rm_reject"], key="rm_reject", disabled=BUSY)
            if ok and any(not v.strip() for v in texts.values()):
                st.error(text["rm_empty"])
            elif ok or no:
                start_agent("model_resume", rm_thread, {"decision": "approve" if ok else "reject", "texts": texts})
                st.rerun()
    else:
        if run and run["outcome"] == "gap_not_found":
            st.error(text["rm_gap_gone"])
        gid = st.selectbox(text["rm_gap"], list(by_id), key="rm_gap", disabled=BUSY,
                           format_func=lambda i: by_id[i]["title"] if i in by_id else i)
        pair = {}
        if gid and rmod.needs_pair(by_id[gid]["card"]):
            st.info(text["rm_need_pair"])
            names = sorted({v["construct"] for v in list_variables().values()
                            if v["status"] == "confirmed" and (v["construct"] or "").strip()})
            c1, c2 = st.columns(2)
            known = by_id[gid]["card"].get("x")
            pair = {"x": c1.selectbox(text["rm_x"], names, key=f"rm_x_{gid}", disabled=BUSY,
                                      index=names.index(known) if known in names else 0),
                    "y": c2.selectbox(text["rm_y"], names, key=f"rm_y_{gid}", disabled=BUSY)}
        if st.button(text["rm_build"], key="rm_build", disabled=BUSY or not gid):
            if pair and (not pair["x"] or not pair["y"] or pair["x"] == pair["y"]):
                st.warning(text["rm_same"])
            else:
                new = f"m-{time.time_ns()}"
                st.session_state.rm_thread, st.session_state.rm_view = new, None
                start_agent("model", new, {"gap_id": gid, "pair": pair})
                st.rerun()
    models = list_research_models()
    if models:
        with st.expander(text["rm_saved"].format(n=len(models))):
            by_thread = {m["thread_id"]: m for m in models}
            tid = st.selectbox(text["rm_pick"], list(by_thread), key="rm_pick",
                               format_func=lambda i: f"{by_thread[i]['model']['title']} · {by_thread[i]['created_at']}"
                               if i in by_thread else i)
            model = by_thread[tid]["model"]
            for h in model["hypotheses"]:
                st.markdown(f"**{h['id']}.** {h['text']}" + (f" *({h['theory']})*" if h["theory"] else ""))
                show_support(h, f"rm_saved_{tid}_{h['id']}")
            show_model(model)
            st.caption(text["rm_note"])
            row = st.container(horizontal=True)
            row.download_button(text["rm_xlsx"], rmod.to_xlsx(model, model_labels()), key="rm_xlsx",
                                file_name="research_model.xlsx",
                                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            row.download_button(text["rm_docx"], rmod.to_docx(model, model_labels()), key="rm_docx",
                                file_name="research_model.docx",
                                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


def show_outcome(out):
    """Steps and messages of the last finished analysis."""
    st.progress(100, text=f"{text['pg_done']} 100%")
    if out["log"]:
        st.markdown(render_log(out["log"], running=False))
    st.markdown(text["done_total"].format(elapsed=fmt_duration(out.get("elapsed", 0))))
    if not out["ok"]:
        st.error(f"Error: {out['error']}")
        return
    st.success(f"{out['n']} relationship(s) · {out['citekey']}")
    st.info(text["msg_go_review"])


def _confirm_yes(args):
    st.session_state.pending_start = args  # picked up by the Analyze tab on the next run


@st.dialog(" ")
def confirm_reanalysis(citekey, when, n_rels, n_pages):
    """Pop-up shown before overwriting an existing analysis."""
    if st.session_state.get("pending_start"):
        st.rerun()  # "Analyze again" was clicked: close the pop-up and start
    st.markdown(f"### {text['dlg_title']}")
    st.markdown(text["dlg_body"].format(key=citekey, when=when, n=n_rels))
    n_approved = count_approved().get(citekey, 0)
    if n_approved:
        st.warning(text["dlg_lost"].format(n=n_approved))
    c_yes, c_no = st.columns(2)
    c_yes.button(text["dlg_yes"], type="primary", use_container_width=True,
                 on_click=_confirm_yes, args=((citekey, n_pages),))
    if c_no.button(text["dlg_no"], use_container_width=True):
        st.rerun()  # close the pop-up, nothing is sent


if _show("analyze"):
    with tab_an:
        st.markdown(text["an_header"])
        papers = list_papers()
        by_key = {p["citekey"]: p for p in papers}
        not_done = [p["citekey"] for p in papers if not p["extracted"]]
        col_pick, col_type = st.columns(2)
        with col_pick:
            if not_done:
                picked = st.selectbox(
                    text["an_pick"], not_done,
                    format_func=lambda k: f"{k} — {(by_key[k].get('title') or '')[:60]}",
                    disabled=BUSY, key="an_pick",
                )
            else:
                picked = None
                st.caption(text["an_all_done"] if papers else text["lib_empty"])
        with col_type:
            typed = st.text_input(text["an_type"], placeholder="Han_2026", disabled=BUSY, key="an_typed").strip()

        # One fixed slot for the note under the inputs. Keeping the layout identical on every run
        # (keyed widgets + fixed slots) lets a rerun in the middle of an analysis (e.g. a language
        # change) redraw the progress in place instead of leaving a faded old copy below it.
        note_slot = st.empty()
        citekey_input = None
        if typed:
            match = next((k for k in by_key if k.lower() == typed.lower()), None)
            if match:
                citekey_input = match
            else:
                note_slot.error(text["an_not_found"].format(key=typed))
        else:
            citekey_input = picked
        if citekey_input and by_key[citekey_input]["extracted"]:
            note_slot.caption(text["an_again_short"].format(when=by_key[citekey_input]["extracted_at"],
                                                          n=count_relationships().get(citekey_input, 0)))

        pending = st.session_state.pop("pending_start", None)  # confirmed in the pop-up
        if pending and not BUSY:
            start_analysis(*pending)
            st.rerun()  # redraw at once with every button locked

        if st.button(text["btn_process"], type="primary", disabled=BUSY or not citekey_input):
            if not (openrouter_key or gemini_key):
                st.error(text["msg_need_key"])
            else:
                args = (citekey_input, by_key[citekey_input]["pages"])
                if by_key[citekey_input]["extracted"]:  # ask before overwriting an earlier analysis
                    confirm_reanalysis(citekey_input, by_key[citekey_input]["extracted_at"],
                                       count_relationships().get(citekey_input, 0), *args[1:])
                else:
                    start_analysis(*args)
                    st.rerun()  # redraw at once with every button locked

        progress_area = st.container()  # filled at the very end of the script (see bottom)
        if not BUSY and st.session_state.get("last_outcome"):
            with progress_area:
                show_outcome(st.session_state.last_outcome)

# ============================================================ TAB: REVIEW RELATIONSHIPS (step 4)
# The relationships table is the official data for the next steps: edits and approvals are
# written to SQLite (st.data_editor does not save by itself). Edits are found by comparing
# the editor's result with the database rows by relationship id, so filters do not matter.
REV_STATUS = {"VERIFIED": "🟢 VERIFIED", "PAGE_FIXED": "🔵 PAGE_FIXED",
              "UNVERIFIED": "🟡 UNVERIFIED", None: "⚪ —"}
REV_OPTIONS = {
    "structural_role": ["direct", "mediation", "moderation"],
    "functional_form": ["linear_positive", "linear_negative", "not_significant", "nonlinear"],
    "relation_type": ["causal", "associational", "configurational"],
    "is_main_or_robustness": ["main", "robustness"],
}
REV_COLUMNS = ["approved", "status", "row_no", "study_id", "hypothesis_id", "iv", "iv_measure", "moderator",
               "mediator", "dv", "dv_measure", "conditions", "structural_role", "functional_form", "relation_type",
               "estimator", "sample", "effect_size", "is_main_or_robustness", "page", "verified_page", "quote"]
REV_READ_ONLY = ["status", "row_no", "verified_page"]
REV_EDITABLE = [c for c in REV_COLUMNS if c not in REV_READ_ONLY]


if _show("review"):
    with tab_rev:
        st.markdown(text["rev_header"])
        st.caption(text["rev_intro"])
        rev_papers = [p for p in list_papers() if p["extracted"]]
        if st.session_state.get("rev_msg"):
            st.success(st.session_state.pop("rev_msg"))
        if not rev_papers:
            st.info(text["rev_none"])
        else:
            n_rel, n_ok = count_relationships(), count_approved()
            rev_keys = [p["citekey"] for p in rev_papers]
            c_pick, c_filter = st.columns([1, 1])
            with c_pick:
                rev_ck = st.selectbox(
                    text["rev_pick"], rev_keys, key="rev_pick", disabled=BUSY,
                    format_func=lambda k: f"{k} ({n_ok.get(k, 0)}/{n_rel.get(k, 0)} ✅)")
            with c_filter:
                rev_filter = st.radio(text["rev_filter"], ["all", "unverified", "unapproved"], horizontal=True,
                                      key="rev_filter", disabled=BUSY,
                                      format_func=lambda f: text[f"rev_f_{f}"])
            rows = list_relationships(rev_ck)
            if not rows:
                st.info(text["rev_empty"])
            else:
                df = pd.DataFrame(rows).set_index("id")
                df["approved"] = df["approved"].fillna(0).astype(bool)
                df["status"] = df["verify_status"].map(lambda s: REV_STATUS.get(s, REV_STATUS[None]))
                st.markdown(text["rev_summary"].format(
                    n=len(df), v=int((df["verify_status"] == "VERIFIED").sum()),
                    f=int((df["verify_status"] == "PAGE_FIXED").sum()),
                    u=int((df["verify_status"] == "UNVERIFIED").sum()), a=int(df["approved"].sum())))
                # the paper's research model first, then the X -> Y rows under it
                render_model(rows, {k: text[f"rev_model_{k}"] for k in ("header", "only_ok", "legend", "empty",
                                                                        "compact", "compact_help", "indirect",
                                                                        "moderation", "mod_line")},
                             key="rev_model", disabled=BUSY)
                if rev_filter == "unverified":
                    view = df[df["verify_status"] == "UNVERIFIED"]
                elif rev_filter == "unapproved":
                    view = df[~df["approved"]]
                else:
                    view = df
                view = view[REV_COLUMNS]
                if view.empty:
                    st.info(text["rev_filtered_empty"])
                    edited, unsaved = view, {}
                else:
                    # Yellow background on the status cell of rows whose quote was not found.
                    # (pandas Styler colours only apply to read-only columns in st.data_editor.)
                    styled = view.style.map(
                        lambda v: "background-color: #fff3b0; color: #5c4a00" if v == REV_STATUS["UNVERIFIED"] else "",
                        subset=["status"])
                    cfg = st.column_config
                    editor_key = f"rev_editor_{rev_ck}_{rev_filter}_{st.session_state.get('rev_ver', 0)}"
                    edited = st.data_editor(
                        styled, key=editor_key, hide_index=True, width="stretch",
                        disabled=True if BUSY else REV_READ_ONLY,
                        column_config={
                            "approved": cfg.CheckboxColumn(text["rev_c_approved"], width="small"),
                            "status": cfg.TextColumn(text["rev_c_status"], help=text["rev_status_help"]),
                            "row_no": cfg.NumberColumn(text["rev_c_row"], width="small"),
                            "study_id": cfg.TextColumn(text["rev_c_study"], width="small"),
                            "hypothesis_id": cfg.TextColumn(text["rev_c_hyp"], width="small"),
                            "iv": cfg.TextColumn(text["rev_c_iv"]),
                            "iv_measure": cfg.TextColumn(text["rev_c_iv_m"]),
                            "moderator": cfg.TextColumn(text["rev_c_mod"]),
                            "mediator": cfg.TextColumn(text["rev_c_med"]),
                            "dv": cfg.TextColumn(text["rev_c_dv"]),
                            "dv_measure": cfg.TextColumn(text["rev_c_dv_m"]),
                            "structural_role": cfg.SelectboxColumn(text["rev_c_role"], options=REV_OPTIONS["structural_role"]),
                            "functional_form": cfg.SelectboxColumn(text["rev_c_form"], options=REV_OPTIONS["functional_form"]),
                            "relation_type": cfg.SelectboxColumn(text["rev_c_type"], options=REV_OPTIONS["relation_type"]),
                            "estimator": cfg.TextColumn(text["rev_c_est"]),
                            "conditions": cfg.TextColumn(text["rev_c_cond"]),
                            "sample": cfg.TextColumn(text["rev_c_sample"]),
                            "effect_size": cfg.TextColumn(text["rev_c_effect"]),
                            "is_main_or_robustness": cfg.SelectboxColumn(text["rev_c_main"],
                                                                         options=REV_OPTIONS["is_main_or_robustness"]),
                            "page": cfg.NumberColumn(text["rev_c_page"], min_value=1, step=1, width="small"),
                            "verified_page": cfg.NumberColumn(text["rev_c_found"], width="small"),
                            "quote": cfg.TextColumn(text["rev_c_quote"], width="large"),
                        })
                    unsaved = review_changes(view, edited, REV_EDITABLE)
                    if unsaved:
                        st.warning(text["rev_unsaved"].format(n=len(unsaved)))

                c_save, c_all = st.columns([1, 1])
                if c_save.button(text["rev_save"], type="primary", disabled=BUSY, key="rev_save"):
                    if not unsaved:
                        st.info(text["rev_nothing"])
                    else:
                        res = update_relationships(unsaved)
                        st.session_state.rev_msg = text["rev_saved"].format(n=res["updated"], m=res["rechecked"])
                        st.session_state.rev_ver = st.session_state.get("rev_ver", 0) + 1  # fresh editor
                        st.rerun()
                if c_all.button(text["rev_approve_all"], help=text["rev_approve_all_help"],
                                disabled=BUSY or bool(unsaved), key="rev_approve_all"):
                    n = approve_verified(rev_ck)
                    st.session_state.rev_msg = text["rev_approved_n"].format(n=n)
                    st.session_state.rev_ver = st.session_state.get("rev_ver", 0) + 1
                    st.rerun()

                # ---- see a quote on its PDF page
                st.markdown(text["rev_view_header"])
                row_labels = {int(r["row_no"]): f"#{int(r['row_no'])} {REV_STATUS.get(r['verify_status'], '')[:2]} "
                                                f"{r['iv']} → {r['dv']}" for _, r in df.iterrows()}
                pick_row = st.selectbox(text["rev_view_pick"], list(row_labels), key=f"rev_view_{rev_ck}",
                                        format_func=lambda n: row_labels[n][:110])
                r = df[df["row_no"] == pick_row].iloc[0]
                show_page = r["verified_page"] if pd.notna(r["verified_page"]) else r["page"]
                if pd.isna(show_page):
                    st.info(text["rev_view_nopage"].format(p="?"))
                else:
                    show_page = int(show_page)
                    page_text = get_page_text(rev_ck, show_page)
                    if not page_text:
                        st.info(text["rev_view_nopage"].format(p=show_page))
                    else:
                        st.markdown(f"> {r['quote']}")
                        box, found = highlight_quote(page_text, r["quote"])
                        st.caption(text["rev_view_page"].format(p=show_page))
                        if not found:
                            st.warning(text["rev_view_nomatch"].format(p=show_page))
                        st.markdown(box, unsafe_allow_html=True)


# ============================================================ TAB: NORMALIZATION (step 3, v2)
NM_STATUS = {"confirmed": "✅", "suggested": "💡", None: "⚪"}
NM_EDITABLE = ["ok", "construct", "polarity"]

if _show("normalize"):
    with tab2:
        st.markdown(text["nm_header"])
        st.caption(text["nm_intro"])
        for kind, msg in st.session_state.pop("nm_msgs", []):
            getattr(st, kind)(msg)
        nm_rels = approved_relationships()
        if not nm_rels:
            st.info(text["nm_no_approved"])
        else:
            nm_vars = collect_variables(nm_rels)
            nm_saved = list_variables()
            status_of = {v["var_key"]: (nm_saved.get(v["var_key"]) or {}).get("status") for v in nm_vars}
            n_conf = sum(s == "confirmed" for s in status_of.values())
            n_sugg = sum(s == "suggested" for s in status_of.values())
            new_vars = [v for v in nm_vars if v["var_key"] not in nm_saved]
            st.markdown(text["nm_summary"].format(n=len(nm_vars), r=len(nm_rels), c=n_conf, s=n_sugg, w=len(new_vars)))

            has_ai = bool(openrouter_key or gemini_key)
            if not has_ai:
                st.caption(text["nm_need_key"])
            if st.button(text["nm_suggest"].format(n=len(new_vars)), help=text["nm_suggest_help"], key="nm_suggest",
                         type="primary", disabled=BUSY or not new_vars or not has_ai):
                start_norm("norm", new_vars, list_constructs())
                st.rerun()   # redraw with every button locked; the progress is followed at the end
            NM_AREAS["norm"] = st.container()

            nm_filter = st.radio(text["nm_filter"], ["all", "todo"], horizontal=True, key="nm_filter",
                                 format_func=lambda f: text[f"nm_f_{f}"], disabled=BUSY)
            table = []
            for v in nm_vars:
                s = nm_saved.get(v["var_key"]) or {}
                if nm_filter == "todo" and s.get("status") == "confirmed":
                    continue
                table.append({"ok": s.get("status") == "confirmed", "status": NM_STATUS.get(s.get("status")),
                              "raw_name": v["raw_name"], "measure": v["measure"], "roles": v["roles"],
                              "papers": v["papers"], "n_rels": v["n_rels"], "construct": s.get("construct") or "",
                              "polarity": "-1" if s.get("polarity") == -1 else "+1", "example": v["example"]})
            nm_df = pd.DataFrame(table, index=[v["var_key"] for v in nm_vars
                                               if not (nm_filter == "todo" and status_of[v["var_key"]] == "confirmed")])
            nm_unsaved = {}
            if not nm_df.empty:
                cfg = st.column_config
                nm_edit = st.data_editor(
                    nm_df, key=f"nm_editor_{nm_filter}_{st.session_state.get('nm_ver', 0)}", hide_index=True,
                    width="stretch", disabled=True if BUSY else [c for c in nm_df.columns if c not in NM_EDITABLE],
                    column_config={
                        "ok": cfg.CheckboxColumn(text["nm_c_ok"], width="small"),
                        "status": cfg.TextColumn(text["nm_c_status"], help=text["nm_status_help"], width="small"),
                        "raw_name": cfg.TextColumn(text["nm_c_raw"]),
                        "measure": cfg.TextColumn(text["nm_c_measure"]),
                        "roles": cfg.TextColumn(text["nm_c_roles"], width="small"),
                        "papers": cfg.TextColumn(text["nm_c_papers"]),
                        "n_rels": cfg.NumberColumn(text["nm_c_n"], width="small"),
                        "construct": cfg.TextColumn(text["nm_c_construct"]),
                        "polarity": cfg.SelectboxColumn(text["nm_c_polarity"], options=["+1", "-1"], width="small"),
                        "example": cfg.TextColumn(text["nm_c_example"], width="large"),
                    })
                nm_unsaved = review_changes(nm_df, nm_edit, NM_EDITABLE)
                if nm_unsaved:
                    st.warning(text["nm_unsaved"].format(n=len(nm_unsaved)))

            def nm_rows_to_save(keys_and_values):
                """Turn {var_key: {ok, construct, polarity}} into rows for save_variables."""
                rows, skipped = [], 0
                info = {v["var_key"]: v for v in nm_vars}
                for k, vals in keys_and_values.items():
                    construct = (vals.get("construct") or "").strip()
                    if vals.get("ok") and not construct:
                        skipped += 1
                        continue
                    old = nm_saved.get(k) or {}
                    rows.append({"var_key": k, "raw_name": info[k]["raw_name"], "measure": info[k]["measure"],
                                 "construct": construct or None,
                                 "polarity": -1 if str(vals.get("polarity")) == "-1" else 1,
                                 "status": "confirmed" if vals.get("ok") else "suggested",
                                 "source": "user" if construct != (old.get("construct") or "") else (old.get("source") or "user"),
                                 "ai_definition": old.get("ai_definition")})
                return rows, skipped

            c_save, c_all, c_xls = st.columns([1, 1.4, 1.4])
            if c_save.button(text["nm_save"], type="primary", key="nm_save", disabled=BUSY):
                if not nm_unsaved:
                    st.info(text["nm_nothing"])
                else:
                    full = {k: {**nm_edit.loc[k, NM_EDITABLE].to_dict()} for k in nm_unsaved}
                    rows, skipped = nm_rows_to_save(full)
                    save_variables(rows)
                    msgs = [("success", text["nm_saved"].format(n=len(rows)))]
                    if skipped:
                        msgs.append(("warning", text["nm_need_construct"].format(n=skipped)))
                    st.session_state.nm_msgs = msgs
                    st.session_state.nm_ver = st.session_state.get("nm_ver", 0) + 1
                    st.rerun()
            shown_suggested = [k for k in nm_df.index if status_of.get(k) == "suggested"
                               and (nm_saved.get(k) or {}).get("construct")]
            if c_all.button(text["nm_confirm_all"], key="nm_confirm_all",
                            disabled=BUSY or bool(nm_unsaved) or not shown_suggested):
                rows, _ = nm_rows_to_save({k: {"ok": True, "construct": nm_saved[k]["construct"],
                                               "polarity": str(nm_saved[k]["polarity"])} for k in shown_suggested})
                save_variables(rows)
                st.session_state.nm_msgs = [("success", text["nm_saved"].format(n=len(rows)))]
                st.session_state.nm_ver = st.session_state.get("nm_ver", 0) + 1
                st.rerun()

            # ---- dictionary
            st.markdown(text["nm_dict_header"])
            st.caption(text["nm_dict_intro"])
            nm_dict = list_constructs()
            if not nm_dict:
                st.caption(text["nm_dict_empty"])
            else:
                d_df = pd.DataFrame([{"name": c["name"], "definition": c["definition"] or "", "n": c["n_variables"]}
                                     for c in nm_dict], index=[c["name"] for c in nm_dict])
                d_edit = st.data_editor(
                    d_df, key=f"nm_dict_{st.session_state.get('nm_ver', 0)}", hide_index=True, width="stretch",
                    disabled=True if BUSY else ["n"],
                    column_config={"name": st.column_config.TextColumn(text["nm_d_name"]),
                                   "definition": st.column_config.TextColumn(text["nm_d_def"], width="large"),
                                   "n": st.column_config.NumberColumn(text["nm_d_n"], width="small")})
                d_changes = review_changes(d_df, d_edit, ["name", "definition"])
                if st.button(text["nm_dict_save"], key="nm_dict_save", disabled=BUSY or not d_changes):
                    renamed = merged = defs = 0
                    for old_name, ch in d_changes.items():
                        name, res = old_name, None
                        if (ch.get("name") or "").strip():
                            res = rename_construct(old_name, ch["name"])
                            renamed += res == "renamed"
                            merged += res == "merged"
                            name = ch["name"].strip()
                        # after a merge the other construct keeps its own definition
                        if "definition" in ch and res != "merged":
                            set_construct_definition(name, (ch["definition"] or "").strip())
                            defs += 1
                    st.session_state.nm_msgs = [("success", text["nm_dict_saved"].format(
                        renamed=renamed, merged=merged, defs=defs))]
                    st.session_state.nm_ver = st.session_state.get("nm_ver", 0) + 1
                    st.rerun()

            # ---- families of constructs (step 3c)
            st.markdown(text["fm_header"])
            st.caption(text["fm_intro"])
            fm_cons = list_constructs()
            if not fm_cons:
                st.caption(text["fm_empty"])
            else:
                fm_state = [c.get("family_status") for c in fm_cons]
                fm_todo = [c for c in fm_cons if c.get("family_status") != "confirmed"]
                st.markdown(text["fm_summary"].format(n=len(fm_cons), c=fm_state.count("confirmed"),
                                                      s=fm_state.count("suggested"), w=fm_state.count(None),
                                                      f=len(list_families())))
                if st.button(text["fm_suggest"].format(n=len(fm_todo)), help=text["fm_suggest_help"], key="fm_suggest",
                             disabled=BUSY or not fm_todo or not has_ai):
                    start_norm("fam", fm_todo, list_families())
                    st.rerun()
                NM_AREAS["fam"] = st.container()

                fm_filter = st.radio(text["fm_filter"], ["all", "todo"], horizontal=True, key="fm_filter",
                                     format_func=lambda f: text[f"fm_f_{f}"], disabled=BUSY)
                fm_shown = [c for c in fm_cons if not (fm_filter == "todo" and c.get("family_status") == "confirmed")]
                fm_names = [c["name"] for c in fm_cons]
                fm_old = {c["name"]: c for c in fm_cons}
                fm_df = pd.DataFrame([{
                    "ok": c.get("family_status") == "confirmed", "status": NM_STATUS.get(c.get("family_status")),
                    "name": c["name"], "n": c["n_variables"], "examples": c.get("examples") or "",
                    "merge_into": c.get("merge_into") or "", "family": c.get("family") or "",
                    "family_polarity": "-1" if c.get("family_polarity") == -1 else "+1",
                    "definition": c.get("definition") or ""} for c in fm_shown],
                    index=[c["name"] for c in fm_shown],
                    columns=["ok", "status", "name", "n", "examples", "merge_into", "family", "family_polarity",
                             "definition"])
                FM_EDITABLE = ["ok", "merge_into", "family", "family_polarity"]
                fm_unsaved = {}
                if not fm_df.empty:
                    cfg = st.column_config
                    fm_edit = st.data_editor(
                        fm_df, key=f"fm_editor_{fm_filter}_{st.session_state.get('nm_ver', 0)}", hide_index=True,
                        width="stretch", disabled=True if BUSY else [c for c in fm_df.columns if c not in FM_EDITABLE],
                        column_config={
                            "ok": cfg.CheckboxColumn(text["fm_c_ok"], width="small"),
                            "status": cfg.TextColumn(text["fm_c_status"], help=text["fm_status_help"], width="small"),
                            "name": cfg.TextColumn(text["fm_c_name"]),
                            "n": cfg.NumberColumn(text["fm_c_n"], width="small"),
                            "examples": cfg.TextColumn(text["fm_c_examples"]),
                            "merge_into": cfg.SelectboxColumn(text["fm_c_merge"], options=[""] + fm_names),
                            "family": cfg.TextColumn(text["fm_c_family"]),
                            "family_polarity": cfg.SelectboxColumn(text["fm_c_polarity"], options=["+1", "-1"],
                                                                   width="small"),
                            "definition": cfg.TextColumn(text["fm_c_def"], width="large"),
                        })
                    fm_unsaved = review_changes(fm_df, fm_edit, FM_EDITABLE)
                    if fm_unsaved:
                        st.warning(text["fm_unsaved"].format(n=len(fm_unsaved)))

                def fm_apply(values: Dict[str, Dict]) -> Tuple[int, int, int]:
                    """values: {construct: {ok, merge_into, family, family_polarity}}. Merges first
                    (a confirmed merge moves the variables to the other construct), then families.
                    Returns (constructs with a family saved, merged, skipped for lack of a family)."""
                    fam = merged = skipped = 0
                    fam_rows = []
                    for name, v in values.items():
                        target = (v.get("merge_into") or "").strip()
                        family = (v.get("family") or "").strip()
                        if v.get("ok") and target and target.lower() != name.lower():
                            merged += rename_construct(name, target) == "merged"
                            continue
                        if v.get("ok") and not family:
                            skipped += 1
                            continue
                        old = fm_old.get(name) or {}
                        fam_rows.append({"name": name, "family": family or None,
                                         "family_polarity": v.get("family_polarity"),
                                         "family_status": "confirmed" if v.get("ok") else ("suggested" if family else None),
                                         "family_source": "user" if family != (old.get("family") or "")
                                         else (old.get("family_source") or "user"),
                                         "merge_into": target or None})
                    fam = sum(1 for r in fam_rows if r["family_status"] == "confirmed")
                    save_construct_families(fam_rows)
                    return fam, merged, skipped

                f_save, f_all = st.columns([1, 1.4])
                if f_save.button(text["fm_save"], type="primary", key="fm_save", disabled=BUSY):
                    if not fm_unsaved:
                        st.info(text["fm_nothing"])
                    else:
                        fam, merged, skipped = fm_apply({k: fm_edit.loc[k, FM_EDITABLE].to_dict() for k in fm_unsaved})
                        msgs = [("success", text["fm_saved"].format(fam=fam, merged=merged))]
                        if skipped:
                            msgs.append(("warning", text["fm_need_family"].format(n=skipped)))
                        st.session_state.nm_msgs = msgs
                        st.session_state.nm_ver = st.session_state.get("nm_ver", 0) + 1
                        st.rerun()
                fm_sugg = [c for c in fm_shown if c.get("family_status") == "suggested"
                           and (c.get("family") or c.get("merge_into"))]
                if f_all.button(text["fm_confirm_all"], key="fm_confirm_all",
                                disabled=BUSY or bool(fm_unsaved) or not fm_sugg):
                    fam, merged, _ = fm_apply({c["name"]: {"ok": True, "merge_into": c.get("merge_into") or "",
                                                           "family": c.get("family") or "",
                                                           "family_polarity": str(c.get("family_polarity") or 1)}
                                               for c in fm_sugg})
                    st.session_state.nm_msgs = [("success", text["fm_saved"].format(fam=fam, merged=merged))]
                    st.session_state.nm_ver = st.session_state.get("nm_ver", 0) + 1
                    st.rerun()

                fm_fams = list_families()
                if fm_fams:
                    st.markdown(text["fm_fam_header"])
                    ff_df = pd.DataFrame([{"name": f["name"], "definition": f["definition"], "n": f["n_constructs"],
                                           "members": f["constructs"]} for f in fm_fams],
                                         index=[f["name"] for f in fm_fams])
                    ff_edit = st.data_editor(
                        ff_df, key=f"fm_fams_{st.session_state.get('nm_ver', 0)}", hide_index=True, width="stretch",
                        disabled=True if BUSY else ["n", "members"],
                        column_config={"name": st.column_config.TextColumn(text["fm_d_name"]),
                                       "definition": st.column_config.TextColumn(text["fm_d_def"], width="large"),
                                       "n": st.column_config.NumberColumn(text["fm_d_n"], width="small"),
                                       "members": st.column_config.TextColumn(text["fm_d_members"], width="large")})
                    ff_changes = review_changes(ff_df, ff_edit, ["name", "definition"])
                    if st.button(text["fm_fam_save"], key="fm_fam_save", disabled=BUSY or not ff_changes):
                        renamed = merged = defs = 0
                        for old_name, ch in ff_changes.items():
                            name, res = old_name, None
                            if (ch.get("name") or "").strip():
                                res = rename_family(old_name, ch["name"])
                                renamed += res == "renamed"
                                merged += res == "merged"
                                name = ch["name"].strip()
                            if "definition" in ch and res != "merged":
                                set_family_definition(name, (ch["definition"] or "").strip())
                                defs += 1
                        st.session_state.nm_msgs = [("success", text["fm_fam_saved"].format(
                            renamed=renamed, merged=merged, defs=defs))]
                        st.session_state.nm_ver = st.session_state.get("nm_ver", 0) + 1
                        st.rerun()

            buffer = io.BytesIO()
            with pd.ExcelWriter(buffer) as xw:
                pd.DataFrame([{**v, **{k: (nm_saved.get(v["var_key"]) or {}).get(k) for k in
                                       ("construct", "polarity", "status")}} for v in nm_vars]).to_excel(
                    xw, index=False, sheet_name="Variables")
                pd.DataFrame(list_constructs(), columns=["name", "definition", "n_variables", "family", "family_polarity",
                                                         "family_status"]).to_excel(
                    xw, index=False, sheet_name="Constructs")
                pd.DataFrame(list_families(), columns=["name", "definition", "n_constructs", "constructs"]).to_excel(
                    xw, index=False, sheet_name="Families")
            c_xls.download_button(text["nm_export"], buffer.getvalue(), file_name="normalized_variables.xlsx",
                                  mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  key="nm_export", disabled=BUSY)


# ============================================================ TAB 3 & 4: later steps
# ============================================================ TAB: KNOWLEDGE GRAPH + GAP MAP (step 5)
if _show("graph"):
    with tab3:
        st.markdown(text["gm_header"])
        st.caption(text["gm_intro"])
        try:  # imported here so a missing library only affects this tab, not the whole app
            from core.gap_map import build_cells, filter_tests, gap_cells, make_figure, network_figure
            from core.graph import build_graph, build_tests, graph_to_json
        except ImportError as e:
            st.error(text["gm_missing_lib"].format(err=e))
            build_tests = None
        if build_tests:
            gm_years_of = {p["citekey"]: p.get("year") for p in list_papers()}
            gm_level = st.radio(text["gm_level"], ["construct", "family"], horizontal=True, key="gm_level",
                                format_func=lambda k: text[f"gm_level_{k}"])
            gm_fams = family_map() if gm_level == "family" else None
            if gm_level == "family" and not gm_fams:
                st.info(text["gm_no_families"])
                gm_fams = None
            gm_tests_all, gm_skipped = build_tests(approved_relationships(), list_variables(), gm_years_of,
                                                   families=gm_fams, include_provisional=False)
            if not gm_tests_all:
                st.info(text["gm_no_tests"])
            else:
                gm_theme = "dark" if st.context.theme.type == "dark" else "light"
                # ---- filters (one row above the chart)
                f1, f2, f3, f4 = st.columns([1.4, 1, 1.3, 1.3], vertical_alignment="bottom")
                years = sorted({t["year"] for t in gm_tests_all if t.get("year")})
                gm_years = (f1.slider(text["gm_f_years"], years[0], years[-1], (years[0], years[-1]), key="gm_years")
                            if len(years) > 1 else None)
                gm_main = f2.checkbox(text["gm_f_main"], key="gm_main")
                ests = sorted({t["estimator"] for t in gm_tests_all if t.get("estimator")})
                gm_est = f3.multiselect(text["gm_f_est"], ests, key="gm_est", placeholder=text["gm_f_all"])
                types = sorted({t["relation_type"] for t in gm_tests_all if t.get("relation_type")})
                gm_type = f4.multiselect(text["gm_f_type"], types, key="gm_type", placeholder=text["gm_f_all"])
                gm_tests = filter_tests(gm_tests_all, years=gm_years, main_only=gm_main,
                                        estimators=gm_est or None, relation_types=gm_type or None)
                cells, rows, cols = build_cells(gm_tests)
                all_cells, all_rows, all_cols = build_cells(gm_tests_all)
                n_counted = sum(c["n"] for c in all_cells.values())
                st.markdown(text["gm_summary_family" if gm_fams else "gm_summary"].format(
                    tests=n_counted, pairs=sum(1 for c in all_cells.values() if c["n"]),
                    nodes=len(set(all_rows) | set(all_cols)), gaps=len(gap_cells(all_cells, all_rows, all_cols)),
                    skipped=len(gm_skipped)))
                if len(gm_tests) != len(gm_tests_all):
                    st.caption(text["gm_after_filter"].format(tests=sum(c["n"] for c in cells.values()),
                                                              pairs=sum(1 for c in cells.values() if c["n"])))
                if gm_fams:
                    no_fam = sorted({c for t in gm_tests_all for c in t.get("no_family") or []})
                    if no_fam:
                        st.caption(text["gm_no_family_note"].format(n=len(no_fam), names=", ".join(no_fam)))
                if gm_skipped:
                    with st.expander(text["gm_skipped"].format(n=len(gm_skipped))):
                        st.dataframe(pd.DataFrame([{**s, "reason": text[f"gm_reason_{s['reason']}"]} for s in gm_skipped]),
                                     hide_index=True, width="stretch")

                # ---- the map
                labels = {s: text[f"gm_l_{s}"] for s in ("positive", "negative", "mixed", "ns", "nonlinear", "empty")}
                labels.update(x=text["gm_axis_x"], y=text["gm_axis_y"], hover_tests=text["gm_hover_tests"],
                              hover_papers=text["gm_hover_papers"], hover_mods=text["gm_hover_mods"],
                              hover_empty=text["gm_hover_empty"])
                pairs = [(x, y) for x in rows for y in cols if x != y]
                picked = None
                if rows and cols:
                    event = st.plotly_chart(make_figure(cells, rows, cols, labels, theme=gm_theme), key="gm_map",
                                            on_select="rerun", selection_mode="points", width="stretch",
                                            config={"displayModeBar": False})
                    pts = (getattr(getattr(event, "selection", None), "points", None) or []) if event else []
                    if pts:
                        picked = (pts[0].get("y"), pts[0].get("x"))  # y axis = X construct, x axis = Y construct
                    st.caption(text["gm_click_hint"])
                pair_names = {f"{x} → {y}": (x, y) for x, y in pairs}
                default = f"{picked[0]} → {picked[1]}" if picked and f"{picked[0]} → {picked[1]}" in pair_names else ""
                choice = st.selectbox(text["gm_pick"], [""] + list(pair_names), key=f"gm_pick_{default}",
                                      index=([""] + list(pair_names)).index(default),
                                      format_func=lambda k: k or text["gm_pick_none"])
                if choice:
                    x, y = pair_names[choice]
                    c = cells.get((x, y))
                    st.markdown(text["gm_pair_header"].format(x=x, y=y))
                    if not c or not c["n"]:
                        st.info(text["gm_pair_empty"])
                    st.button(text["ag_cell_btn"], key="ag_cell", disabled=BUSY, on_click=ask_agent_about,
                              args=(text["ag_cell_q"].format(x=x, y=y), "family" if gm_fams else "construct"))
                    if c:
                        if c["n"]:
                            st.markdown(text["gm_pair_counts"].format(n=c["n"], pos=c["pos"], neg=c["neg"], ns=c["ns"],
                                                                      nl=c["nonlinear"], papers=len(c["papers"])))
                        if c["moderators"]:
                            st.markdown(text["gm_pair_mods"].format(m=", ".join(sorted(c["moderators"]))))
                        st.dataframe(pd.DataFrame([{
                            text["gm_c_paper"]: t["citekey"], text["gm_c_year"]: t["year"],
                            **({text["gm_c_constructs"]: f"{t['x_construct']} → {t['y_construct']}"} if gm_fams else {}),
                            text["gm_c_raw"]: f"{t['raw_iv']} → {t['raw_dv']}" + (f" [× {', '.join(t['moderators'])}]"
                                                                                  if t["moderators"] else ""),
                            text["gm_c_sign"]: t["sign"], text["gm_c_flip"]: text["gm_flip_yes"] if t["flipped"] else "",
                            text["gm_c_role"]: t["role"], text["gm_c_est"]: t["estimator"], text["gm_c_main"]: t["main"],
                            text["gm_c_page"]: t["page"], text["gm_c_check"]: REV_STATUS.get(t["verify_status"], ""),
                            text["gm_c_quote"]: t["quote"]} for t in c["tests"]]), hide_index=True, width="stretch")

                # ---- network
                st.markdown(text["gm_net_header"])
                gm_graph = build_graph(gm_tests)
                st.plotly_chart(network_figure(gm_graph, {"node_hover": text["gm_net_hover"]}, theme=gm_theme),
                                key="gm_net", width="stretch", config={"displayModeBar": False})
                st.download_button(text["gm_json"], json.dumps(graph_to_json(build_graph(gm_tests_all)), ensure_ascii=False,
                                                             indent=2).encode("utf-8"),
                                   file_name="knowledge_graph.json", mime="application/json", key="gm_json")
if _show("chat"):
    with tab4:
        st.markdown(text["ag_header"])
        st.caption(text["ag_intro"])
        try:  # imported here so a missing library only affects this tab, not the whole app
            from core import agent as gap_agent
        except ImportError as e:
            st.error(text["ag_missing_lib"].format(err=e))
            gap_agent = None
        if gap_agent:
            ag_thread = st.session_state.get("ag_thread")
            # while a job runs, the last view is shown again (locked), so the layout stays stable
            ag_open, ag_run = st.session_state.get("ag_view", ([], None)) if BUSY else ([], None)
            if gap_agent.has_checkpoints() and not BUSY:
                ag_saver = gap_agent.open_checkpointer()
                try:
                    ag_graph = gap_agent.build_agent(None, ag_saver)   # reading only: no LLM is called
                    ag_open = gap_agent.open_reviews(ag_graph)
                    if ag_thread is None and not st.session_state.get("ag_q") and ag_open:
                        ag_thread = ag_open[0]["thread_id"]            # continue where the user stopped
                    if ag_thread:
                        ag_run = gap_agent.result(ag_graph, ag_thread)
                finally:
                    ag_saver.conn.close()
            st.session_state.ag_view = (ag_open, ag_run)
            if not (openrouter_key or gemini_key):
                st.caption(text["ag_need_key"])
            ag_q = st.text_area(text["ag_question"], key="ag_q", placeholder=text["ag_placeholder"], height=80,
                                disabled=BUSY, on_change=lambda: st.session_state.update(ag_level="construct"))
            if st.button(text["ag_ask"], key="ag_ask", type="primary",
                         disabled=BUSY or not (openrouter_key or gemini_key)):
                if not ag_q.strip():
                    st.warning(text["ag_empty_q"])
                else:
                    ag_new = f"q-{time.time_ns()}"
                    st.session_state.ag_thread, st.session_state.ag_view = ag_new, ([], None)
                    start_agent("start", ag_new, ag_q.strip(), st.session_state.get("ag_level", "construct"))
                    st.rerun()
            if ag_open:
                ids = [o["thread_id"] for o in ag_open if o["thread_id"] != ag_thread]
                names = {o["thread_id"]: o["question"] for o in ag_open}
                if ids:
                    ag_pick = st.selectbox(text["ag_open"], [""] + ids, key="ag_open_pick", disabled=BUSY,
                                           format_func=lambda i: names.get(i) or text["ag_open_none"])
                    if ag_pick and not BUSY:
                        st.session_state.ag_thread = ag_pick
                        st.rerun()
            AG_AREA = st.container()
            if st.session_state.get("ag_error") and not BUSY:
                st.error(text["ag_failed"].format(err=st.session_state.pop("ag_error")))
            if ag_run:
                if ag_run.get("question"):
                    st.markdown(text["ag_current"].format(q=ag_run["question"]))
                show_agent_run(ag_run, ag_thread)
            ag_saved = list_approved_gaps()
            if ag_saved:
                with st.expander(text["ag_saved_list"].format(n=len(ag_saved))):
                    st.dataframe(pd.DataFrame([{
                        text["ag_f_title"]: g["title"], text["ag_c_type"]: text.get(f"ag_type_{g['gap_type']}", g["gap_type"]),
                        text["ag_f_research_question"]: g["research_question"],
                        text["ag_c_status"]: text.get(f"ag_st_{g['status']}", g["status"]),
                        text["ag_c_date"]: g["created_at"]} for g in ag_saved]), hide_index=True, width="stretch")
                if EMBED is None:        # the new interface has a screen of its own for the model (B2)
                    show_model_section(ag_saved)
if EMBED == "model":
    AG_AREA = st.container()
    md_saved = list_approved_gaps()
    if md_saved:
        show_model_section(md_saved)
    else:
        st.info(text["md_no_gaps"])


# ============================================================ running analysis
# Followed LAST, so every tab is drawn (with its buttons disabled) before we wait here.
# In the new interface the job is followed only on the screen that owns it (the sidebar job
# monitor shows it everywhere else), so other screens never wait here.
_JOB_SECTION = {"analysis": "analyze", "agent": "chat"}


def _job_section(job):
    """The section that follows a job; a research-model job has its own screen in the new interface."""
    if job.get("kind") == "agent" and str(job.get("op", "")).startswith("model") and EMBED is not None:
        return "model"
    return _JOB_SECTION.get(job.get("kind", "analysis"), "normalize")


if BUSY and _show(_job_section(JOB)):
    if JOB.get("kind", "analysis") == "analysis":
        with progress_area:
            follow_analysis(JOB)
    elif JOB["kind"] == "agent":
        with AG_AREA or st.container():
            follow_agent(JOB)
    else:
        with NM_AREAS.get(JOB["kind"]) or NM_AREAS.get("norm") or st.container():
            follow_norm(JOB)
