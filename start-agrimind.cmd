@echo off
REM Double-click to start Agri Mind (runs start-agrimind.ps1 without changing the system script policy)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-agrimind.ps1"
echo.
pause
