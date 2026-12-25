@echo off
REM Double-click: shows (and copies) the public website address, also used by the phone app
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0show-phone-address.ps1"
echo.
pause
