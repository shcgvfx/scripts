@echo off
REM 설명: 같은 폴더의 repair_mca_mcp.ps1을 실행합니다.
REM 사용: 더블클릭 후 결과를 확인합니다. 두 파일은 같은 폴더에 두세요.
REM 가상환경과 Codex 설정을 변경합니다. 준비 조건과 백업 범위는 ps1 상단 주석을 읽으세요.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0repair_mca_mcp.ps1"
if errorlevel 1 (
  echo Installation failed. Please copy the error above.
)
pause
