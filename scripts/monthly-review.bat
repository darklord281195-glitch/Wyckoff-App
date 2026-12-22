@echo off
REM Review wyckoff-app hang thang bang Claude Code: chay lai backtest, doc code + so lieu, lap KE HOACH toi uu
REM (chi doc, chi ghi vao logs\), roi gui tom tat Telegram de nguoi dung duyet. Khong sua code.
REM Task Scheduler goi luc 07:30 ngay 1 hang thang (register-task.ps1). Chay tay: scripts\monthly-review.bat
chcp 65001 >nul
cd /d "%~dp0.."
if not exist logs mkdir logs
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMM"') do set YM=%%i
del /q logs\monthly-telegram.txt 2>nul

REM 1) So lieu moi nhat (~13 phut). app.backtest chay du ma nen cap nhat luon thong ke tren trang ma va trang Ket qua.
pushd backend
.venv\Scripts\python.exe -X utf8 -m app.backtest > ..\logs\monthly-backtest-%YM%.txt 2>&1
.venv\Scripts\python.exe -X utf8 -m app.backtest --portfolio > ..\logs\monthly-portfolio-%YM%.txt 2>&1
.venv\Scripts\python.exe -X utf8 -m app.setup_bt > ..\logs\setup-bt-last.txt 2>&1
.venv\Scripts\python.exe -X utf8 -m app.rank_bt --book > ..\logs\topbook-bt-last.txt 2>&1
.venv\Scripts\python.exe -X utf8 -m app.health > ..\logs\monthly-health-%YM%.txt 2>&1
.venv\Scripts\python.exe -X utf8 -m app.monthly > ..\logs\monthly-prep.txt 2>&1
popd
set PY=backend\.venv\Scripts\python.exe -X utf8 -c
git log --since="1 month ago" --stat --date=short > logs\monthly-git.txt 2>&1

REM 2) Claude Code doc va lap ke hoach (chi ghi vao logs\)
REM Quyen Edit(./logs/**) gom ca tao file moi. Chan Bash/PowerShell: doi thu muc thi ./logs tro sai cho, khong ghi duoc (loi 18/12/2026)
type scripts\monthly-review.md | claude -p --max-turns 80 --allowedTools "Read" "Grep" "Glob" "Edit(./logs/**)" --disallowedTools "Bash" "PowerShell" > logs\monthly-last-run.txt 2>&1

REM 3) Gui Telegram de nguoi dung duyet
if exist logs\monthly-telegram.txt goto send
%PY% "import sys; sys.path.insert(0, 'backend'); from app import notify; notify.enabled() and notify.send_text('!! Review hang thang bi loi: xem logs/monthly-last-run.txt')"
goto end
:send
%PY% "import sys; sys.path.insert(0, 'backend'); from app import notify; notify.enabled() and notify.send_text(open('logs/monthly-telegram.txt', encoding='utf-8').read())"
:end
