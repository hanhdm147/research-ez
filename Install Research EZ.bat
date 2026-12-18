@echo off
rem First-time install: creates .venv, installs the requirements, creates .env if missing, then starts the app.
rem It does not ask for any API key. Keys are added later in Settings. Safe to run again.
chcp 65001 >nul
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install

set "PY="
call :try py -3.14
call :try py -3.13
call :try python
if not defined PY goto no_python

echo [1/3] Creating .venv ...
%PY% -m venv .venv
if errorlevel 1 goto failed

:install
echo [2/3] Installing packages. The first time takes several minutes and needs internet ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
if not exist ".env" copy ".env.example" ".env" >nul

echo [3/3] Starting Research EZ. Next time, double-click "Research EZ v2.bat".
".venv\Scripts\python.exe" launcher.py %*
if errorlevel 1 pause
exit /b

:try
if defined PY exit /b
%* -c "import sys; sys.exit(0 if (3, 13) <= sys.version_info[:2] <= (3, 14) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=%*"
exit /b

:no_python
echo Python 3.13 or 3.14 was not found. Install it from https://www.python.org/downloads/ and run this file again.
echo Không tìm thấy Python 3.13 hoặc 3.14. Hãy cài Python rồi chạy lại file này.
echo 找不到 Python 3.13 或 3.14。請先安裝 Python，再重新執行此檔案。
pause
exit /b 1

:failed
echo Installation failed. Check the internet connection and the messages above, then run this file again.
echo Cài đặt thất bại. Kiểm tra mạng và thông báo phía trên rồi chạy lại.
echo 安裝失敗。請檢查網路與上方訊息後重新執行。
pause
exit /b 1
