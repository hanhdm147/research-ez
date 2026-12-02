@echo off
rem Double-click this file to start Research EZ (no need to type streamlit commands).
rem It uses the project's .venv and opens the NEW interface (APP_v2.py) in its own window.
rem The classic 7 tabs are inside it ("Classic view"). Classic alone: launcher.py --classic. See launcher.py.
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Không tìm thấy .venv. Hãy tạo .venv rồi chạy: pip install -r requirements.txt
  echo .venv was not found. Create it and run: pip install -r requirements.txt
  echo 找不到 .venv。請建立 .venv 並執行：pip install -r requirements.txt
  pause
  exit /b 1
)
".venv\Scripts\python.exe" launcher.py %*
if errorlevel 1 pause
