@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0repair_mca_mcp.ps1"
if errorlevel 1 (
  echo Installation failed. Please copy the error above.
)
pause
