@echo off
rem Run once: puts a "Research EZ" icon on the Desktop that starts the app with one click.
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Không tìm thấy .venv. Hãy tạo .venv rồi chạy: pip install -r requirements.txt
  echo .venv was not found. Create it and run: pip install -r requirements.txt
  echo 找不到 .venv。請建立 .venv 並執行：pip install -r requirements.txt
  pause
  exit /b 1
)
".venv\Scripts\python.exe" launcher.py --shortcut
pause
