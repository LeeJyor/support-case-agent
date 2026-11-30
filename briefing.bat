@echo off
rem 아침 케이스 브리핑 (Windows). 더블클릭으로 실행한다.
rem 1) 처음 한 번은 파이썬 가상환경과 패키지를 자동 설치한다 (몇 분 걸림)
rem 2) 다운로드 폴더에서 가장 최근 my_cases.export*.json 파일을 찾아 브리핑을 만든다
rem 3) 결과를 briefing.txt 로 저장하고 메모장으로 연다
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
rem 가상환경은 OneDrive 동기화를 피하려고 프로젝트 폴더 밖(%LOCALAPPDATA%)에 만든다
set "VENV=%LOCALAPPDATA%\support-case-agent\venv"
set "PY=%VENV%\Scripts\python.exe"

if not exist "%PY%" (
  echo [1/3] 처음 실행: 파이썬 환경을 만듭니다...
  py -V:3.13 -c "1" >nul 2>&1 && (py -V:3.13 -m venv "%VENV%") || (py -m venv "%VENV%")
  if not exist "%PY%" (
    echo 파이썬을 찾지 못했습니다. 'py install 3.13' 을 실행한 뒤 다시 시도하세요.
    pause & exit /b 1
  )
  "%PY%" -m pip install -q -r requirements.txt || (echo 패키지 설치 실패 & pause & exit /b 1)
)

echo [2/3] 내보내기 파일을 찾습니다...
set "EXPORT="
for /f "delims=" %%F in ('dir /b /o-d "%USERPROFILE%\Downloads\my_cases.export*.json" 2^>nul') do if not defined EXPORT set "EXPORT=%USERPROFILE%\Downloads\%%F"
if not defined EXPORT (
  echo 다운로드 폴더에 my_cases.export.json 이 없습니다.
  echo 케이스 시스템 화면에서 '내 케이스 내보내기' 즐겨찾기를 먼저 누르세요.
  pause & exit /b 1
)
echo     %EXPORT%

echo [3/3] 브리핑을 만듭니다...
set "TICKET_SOURCE=file:%EXPORT%"
if not defined AI_PROVIDER set AI_PROVIDER=none
"%PY%" -m agent.briefing > briefing.txt 2>&1
start "" notepad briefing.txt
endlocal
