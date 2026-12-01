# 케이스 대시보드 제거. 설정 앱의 '설치된 앱' 또는 시작 메뉴의 '제거' 바로가기에서 실행된다.
# 옵션: -KeepData  설정(config.env)과 확인 기록(data\seen.txt)을 남긴다 / -Quiet  질문 없이 제거
param([switch]$KeepData, [switch]$Quiet)

$AppName = '케이스 대시보드'
$Root    = Join-Path $env:LOCALAPPDATA 'Programs\CaseDashboard'

if (-not $Quiet -and (Read-Host "$AppName 을(를) 제거할까요? (y/N)") -notmatch '^[yY]') { exit 0 }

$pidFile = Join-Path $Root 'data\dashboard.pid'
if (Test-Path $pidFile) {
    $old = Get-Content $pidFile -ErrorAction SilentlyContinue
    if ($old) { cmd /c "taskkill /PID $old /T /F >nul 2>&1" }
}

Remove-Item (Join-Path ([Environment]::GetFolderPath('Programs')) $AppName) -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) "$AppName.lnk") -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath('Startup')) "$AppName.lnk") -Force -ErrorAction SilentlyContinue
Remove-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CaseDashboard' -Recurse -Force -ErrorAction SilentlyContinue

# 이 스크립트가 app 폴더 안에서 실행 중이므로, 지우는 일은 잠시 뒤 별도 프로세스에 맡긴다
if ($KeepData) {
    $targets = "'$Root\app','$Root\venv'"
} else {
    $targets = "'$Root'"
}
$cmd = "Start-Sleep -Seconds 2; Remove-Item $targets -Recurse -Force -ErrorAction SilentlyContinue"
Start-Process powershell.exe -WindowStyle Hidden -ArgumentList '-NoProfile', '-Command', $cmd

Write-Host "$AppName 을(를) 제거했습니다." -ForegroundColor Green
if ($KeepData) { Write-Host "설정과 기록은 남겼습니다: $Root" }
if (-not $Quiet) { Start-Sleep -Seconds 2 }
