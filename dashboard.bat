@echo off
rem 케이스 대시보드 (Windows). 더블클릭하면 브라우저에 대시보드가 열린다.
rem 1) 처음 한 번은 파이썬 가상환경과 패키지를 자동 설치한다 (몇 분 걸림)
rem 2) 다운로드 폴더에서 가장 최근 my_cases.export*.json 파일을 찾아 브리핑을 만든다
rem 3) 창을 닫으면 대시보드도 꺼진다. 새 내보내기 파일이 생기면 화면이 자동으로 바뀐다
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
rem 가상환경은 OneDrive 동기화를 피하려고 프로젝트 폴더 밖(%LOCALAPPDATA%)에 만든다
set "VENV=%LOCALAPPDATA%\support-case-agent\venv"
set "PY=%VENV%\Scripts\python.exe"

if not exist "%PY%" (
  echo [1/2] 처음 실행: 파이썬 환경을 만듭니다...
  py -V:3.13 -c "1" >nul 2>&1 && (py -V:3.13 -m venv "%VENV%") || (py -m venv "%VENV%")
  if not exist "%PY%" (
    echo 파이썬을 찾지 못했습니다. 'py install 3.13' 을 실행한 뒤 다시 시도하세요.
    pause & exit /b 1
  )
  "%PY%" -m pip install -q -r requirements.txt || (echo 패키지 설치 실패 & pause & exit /b 1)
)

echo [2/2] 대시보드를 엽니다. 이 창을 닫으면 대시보드가 꺼집니다.
set "TICKET_SOURCE=file:%USERPROFILE%\Downloads"
if not defined AI_PROVIDER set AI_PROVIDER=none
set STREAMLIT_SERVER_HEADLESS=true
set STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
set STREAMLIT_CLIENT_TOOLBAR_MODE=minimal
start "" cmd /c "timeout /t 5 >nul & start http://localhost:8501"
"%PY%" -m streamlit run ui\app.py --server.address 127.0.0.1 --server.port 8501
endlocal
