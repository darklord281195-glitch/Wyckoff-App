# Dang ky lich quet Wyckoff luc 15:30 thu 2-6 trong Windows Task Scheduler.
# Chay:  powershell -ExecutionPolicy Bypass -File D:\wyckoff-app\scripts\register-task.ps1
# Go:    Unregister-ScheduledTask -TaskName "Wyckoff Scanner" -Confirm:$false
$bat = Join-Path $PSScriptRoot "scan.bat"
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$bat`""
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 3:30PM
# StartWhenAvailable: may tat/ngu luc 15:30 thi chay bu khi bat lai
# 2 tham so ...Batteries: mac dinh Windows khong chay task khi dung pin va dung task khi rut sac (22/12/2026 bi ngat luc 14:28)
# 45 phut: cho nen VNINDEX toi da 20 phut + quet 2-7 phut + luu khop lenh 4-5 phut
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 45) -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Wyckoff Scanner" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Quet Wyckoff cuoi ngay va gui Telegram" -Force | Out-Null
Write-Host "Da dang ky task 'Wyckoff Scanner' (15:30, thu 2-6)."

# Tu mua thu nghiem: 14:05 thu 2-6, quet 14:10-14:25 (moi 5 phut) roi tu tat; khong canh bao gia. Go: Unregister-ScheduledTask -TaskName "Wyckoff Intraday"
$bat2 = Join-Path $PSScriptRoot "intraday.bat"
$action2 = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$bat2`" --loop --only-auto"
$trigger2 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 2:05PM
$settings2 = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 40) -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Wyckoff Intraday" -Action $action2 -Trigger $trigger2 -Settings $settings2 `
    -Description "Tu mua thu nghiem 14h10-14h29 (so lenh thu nghiem)" -Force | Out-Null
Write-Host "Da dang ky task 'Wyckoff Intraday' (14:05-14:29, thu 2-6)."

# Xem lai so lenh thu nghiem: 16:00 thu 6 (Claude Code chi doc, ghi bao cao vao logs\, gui tom tat Telegram). Go: Unregister-ScheduledTask -TaskName "Wyckoff Weekly Review"
$bat3 = Join-Path $PSScriptRoot "weekly-review.bat"
$action3 = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$bat3`""
$trigger3 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Friday -At 4:00PM
$settings3 = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Wyckoff Weekly Review" -Action $action3 -Trigger $trigger3 -Settings $settings3 `
    -Description "Xem lai so lenh thu nghiem hang tuan" -Force | Out-Null
Write-Host "Da dang ky task 'Wyckoff Weekly Review' (16:00 thu 6)."

# Kiem tra suc khoe he thong: 16:30 thu 2-6 (chua quet phien hom nay, loi tai du lieu, task loi...) -> gui Telegram neu co loi. Go: Unregister-ScheduledTask -TaskName "Wyckoff Watchdog"
$bat4 = Join-Path $PSScriptRoot "health.bat"
$action4 = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$bat4`" --notify"
$trigger4 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 4:30PM
$settings4 = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Wyckoff Watchdog" -Action $action4 -Trigger $trigger4 -Settings $settings4 `
    -Description "Kiem tra suc khoe he thong Wyckoff, bao Telegram khi co loi" -Force | Out-Null
Write-Host "Da dang ky task 'Wyckoff Watchdog' (16:30, thu 2-6)."

# Review hang thang: 07:30 ngay 1 moi thang (chay lai backtest, Claude Code doc code + so lieu, lap ke hoach vao logs\,
# gui Telegram de nguoi dung duyet; khong sua code). Go: Unregister-ScheduledTask -TaskName "Wyckoff Monthly Review"
# New-ScheduledTaskTrigger khong co lich theo thang nen tao bang schtasks roi dat Settings nhu cac task khac.
$bat5 = Join-Path $PSScriptRoot "monthly-review.bat"
schtasks /Create /TN "Wyckoff Monthly Review" /TR "cmd.exe /c $bat5" /SC MONTHLY /D 1 /ST 07:30 /F | Out-Null
$settings5 = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 90) -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Set-ScheduledTask -TaskName "Wyckoff Monthly Review" -Settings $settings5 | Out-Null
Write-Host "Da dang ky task 'Wyckoff Monthly Review' (07:30 ngay 1 hang thang)."
