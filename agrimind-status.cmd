@echo off
REM Double-click: writes a status report to laptop-data\status.txt and shows it
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0agrimind-status.ps1"
echo.
pause
