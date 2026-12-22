@echo off
REM Canh bao gia trong phien (cham cat lo / muc tieu / vung mua). Task Scheduler goi luc 9:10 thu 2-6 voi --loop.
chcp 65001 >nul
cd /d "%~dp0..\backend"
REM Task Scheduler (--loop): ghi log ra logs\intraday-last.log de biet vi sao dung giua chung
if not "%1"=="--loop" goto run
echo Dang canh tin hieu trong phien. KHONG dong cua so nay, het gio no tu tat.
".venv\Scripts\python.exe" -X utf8 -u -m app.intraday %* > "..\logs\intraday-last.log" 2>&1
goto :eof
:run
".venv\Scripts\python.exe" -X utf8 -m app.intraday %*
