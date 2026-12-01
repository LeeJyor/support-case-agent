@echo off
rem 케이스 대시보드 설치. 이 파일을 더블클릭하세요 (관리자 권한 필요 없음).
chcp 65001 >nul
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
