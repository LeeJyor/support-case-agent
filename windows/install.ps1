# 케이스 대시보드 설치 프로그램 (Windows, 사용자 계정에만 설치 / 관리자 권한 불필요)
# 실행: install.bat 더블클릭  (또는 powershell -ExecutionPolicy Bypass -File install.ps1)
# 옵션: -AutoStart  로그인할 때 대시보드 자동 실행 / -Quiet  질문 없이 기본값으로 설치
param([switch]$AutoStart, [switch]$Quiet)

$ErrorActionPreference = 'Stop'
$Version  = '1.0.0'
$AppName  = '케이스 대시보드'
$Root     = Join-Path $env:LOCALAPPDATA 'Programs\CaseDashboard'
$AppDir   = Join-Path $Root 'app'
$Venv     = Join-Path $Root 'venv'
$Src      = Split-Path -Parent $PSScriptRoot   # 저장소 루트
$UninstKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CaseDashboard'

function Step($n, $msg) { Write-Host "[$n/6] $msg" -ForegroundColor Cyan }
function Fail($msg) { Write-Host "설치 실패: $msg" -ForegroundColor Red; if (-not $Quiet) { Read-Host '엔터를 누르면 닫힙니다' }; exit 1 }
function Ask($q) { if ($Quiet) { return $false }; return (Read-Host "$q (y/N)") -match '^[yY]' }

# 1. 파이썬 찾기 (3.10 이상)
Step 1 '파이썬을 확인합니다'
function Find-Python {
    $cands = @(
        @('py', '-V:3.13'), @('py', '-3'), @('python'),
        @("$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"),
        @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe")
    )
    foreach ($c in $cands) {
        try {
            $exe = $c[0]; $args_ = @($c | Select-Object -Skip 1)
            $out = & $exe @args_ -c 'import sys;print(sys.version_info>=(3,10), sys.executable)' 2>$null
            if ($LASTEXITCODE -eq 0 -and $out -match '^True (.+)$') { return $Matches[1].Trim() }
        } catch {}
    }
    return $null
}
$Python = Find-Python
if (-not $Python) {
    if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask '파이썬 3.13이 없습니다. winget으로 설치할까요?')) {
        winget install -e --id Python.Python.3.13 --scope user --accept-package-agreements
        $Python = Find-Python
    }
    if (-not $Python) { Fail '파이썬 3.10 이상이 필요합니다. https://www.python.org/downloads/ 에서 설치한 뒤 다시 실행하세요.' }
}
Write-Host "    $Python"

# 2. 실행 중인 대시보드 끄기 (재설치·업데이트 대비)
Step 2 '이전 버전을 정리합니다'
$pidFile = Join-Path $Root 'data\dashboard.pid'
if (Test-Path $pidFile) {
    $old = Get-Content $pidFile -ErrorAction SilentlyContinue
    if ($old) { cmd /c "taskkill /PID $old /T /F >nul 2>&1" }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}
if (Test-Path $AppDir) { Remove-Item $AppDir -Recurse -Force }

# 3. 프로그램 파일 복사
Step 3 '프로그램 파일을 복사합니다'
New-Item -ItemType Directory -Force -Path $AppDir, (Join-Path $Root 'data') | Out-Null
foreach ($d in 'agent', 'ui') {
    if (-not (Test-Path (Join-Path $Src $d))) { Fail "$d 폴더가 없습니다. 저장소 전체를 받은 뒤 windows\install.bat 을 실행하세요." }
    Copy-Item (Join-Path $Src $d) $AppDir -Recurse -Force -Exclude '__pycache__'
}
Copy-Item (Join-Path $PSScriptRoot 'launcher.py'), (Join-Path $PSScriptRoot 'uninstall.ps1'), (Join-Path $PSScriptRoot 'requirements-desktop.txt') $AppDir -Force
Get-ChildItem $AppDir -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

# 4. 가상환경과 패키지
Step 4 '패키지를 설치합니다 (처음엔 몇 분 걸립니다)'
if (-not (Test-Path (Join-Path $Venv 'Scripts\python.exe'))) { & $Python -m venv $Venv; if ($LASTEXITCODE) { Fail '가상환경을 만들지 못했습니다.' } }
$VPy  = Join-Path $Venv 'Scripts\python.exe'
$VPyw = Join-Path $Venv 'Scripts\pythonw.exe'
& $VPy -m pip install -q --disable-pip-version-check --upgrade -r (Join-Path $AppDir 'requirements-desktop.txt')
if ($LASTEXITCODE) { Fail '패키지 설치에 실패했습니다. 사내 프록시나 네트워크를 확인하세요.' }

# 5. 설정 파일 (이미 있으면 유지)
Step 5 '설정 파일을 준비합니다'
$Config = Join-Path $Root 'config.env'
if (-not (Test-Path $Config)) {
    $downloads = (New-Object -ComObject Shell.Application).NameSpace('shell:Downloads').Self.Path
    if (-not $downloads) { $downloads = Join-Path $env:USERPROFILE 'Downloads' }
@"
# 케이스 대시보드 설정. 바꾼 뒤 대시보드를 껐다 켜면 적용됩니다.
# 내보내기 파일(my_cases.export*.json)을 찾을 폴더
EXPORT_DIR=$downloads
# 대시보드 주소 포트 (http://localhost:8501)
PORT=8501
# 화면 자동 새로고침 간격(초)
DASHBOARD_REFRESH_SECONDS=5
# 내 이름. 비우면 내보내기 파일의 owner 를 씁니다. 예: Sora Lee (CSS)
CASE_OWNER=
# 개발 단계로 보는 상태 접두어 (쉼표로 구분)
DEV_STATUS_PREFIXES=C5_DEV
# AI 요약은 회사 승인 전까지 끕니다
AI_PROVIDER=none
"@ | Set-Content -Path $Config -Encoding UTF8
}

# 6. 바로가기와 제거 등록
Step 6 '바로가기를 만듭니다'
$shell = New-Object -ComObject WScript.Shell
$Launcher = Join-Path $AppDir 'launcher.py'
$Menu = Join-Path ([Environment]::GetFolderPath('Programs')) $AppName
New-Item -ItemType Directory -Force -Path $Menu | Out-Null
function New-Link($path, $target, $arguments, $desc) {
    $l = $shell.CreateShortcut($path)
    $l.TargetPath = $target; $l.Arguments = $arguments; $l.WorkingDirectory = $AppDir; $l.Description = $desc
    $l.IconLocation = "$env:SystemRoot\System32\shell32.dll,165"
    $l.Save()
}
$q = '"' + $Launcher + '"'
$UninstallCmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$AppDir\uninstall.ps1`""
New-Link (Join-Path $Menu "$AppName.lnk")       $VPyw "$q dashboard" '대시보드를 켜고 브라우저로 엽니다'
New-Link (Join-Path $Menu '대시보드 끄기.lnk')  $VPyw "$q stop"      '켜져 있는 대시보드를 끕니다'
New-Link (Join-Path $Menu '텍스트 브리핑.lnk')  $VPyw "$q briefing"  '브리핑을 메모장으로 엽니다'
New-Link (Join-Path $Menu '설정 열기.lnk')      "$env:SystemRoot\notepad.exe" "`"$Config`"" '설정 파일을 엽니다'
New-Link (Join-Path $Menu "$AppName 제거.lnk")  'powershell.exe' "-NoProfile -ExecutionPolicy Bypass -File `"$AppDir\uninstall.ps1`"" '프로그램을 제거합니다'
New-Link (Join-Path ([Environment]::GetFolderPath('Desktop')) "$AppName.lnk") $VPyw "$q dashboard" '대시보드를 켜고 브라우저로 엽니다'

$Startup = Join-Path ([Environment]::GetFolderPath('Startup')) "$AppName.lnk"
if ($AutoStart -or (Ask '로그인할 때 대시보드를 자동으로 켤까요?')) {
    New-Link $Startup $VPyw "$q dashboard" '로그인 시 대시보드 자동 실행'
    Write-Host '    로그인 시 자동 실행: 켬'
}

New-Item -Path $UninstKey -Force | Out-Null
$props = @{
    DisplayName = $AppName; DisplayVersion = $Version; Publisher = 'support-case-agent'
    InstallLocation = $Root; UninstallString = $UninstallCmd; NoModify = 1; NoRepair = 1
    DisplayIcon = "$env:SystemRoot\System32\shell32.dll,165"
}
foreach ($k in $props.Keys) {
    $type = if ($props[$k] -is [int]) { 'DWord' } else { 'String' }
    New-ItemProperty -Path $UninstKey -Name $k -Value $props[$k] -PropertyType $type -Force | Out-Null
}

Write-Host ''
Write-Host "설치 완료 ($Version): $Root" -ForegroundColor Green
Write-Host "바탕화면과 시작 메뉴의 '$AppName' 으로 실행합니다."
Start-Process $VPyw -ArgumentList "$q dashboard" -WorkingDirectory $AppDir
if (-not $Quiet) { Read-Host '엔터를 누르면 닫힙니다' }
