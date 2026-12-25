@echo off
REM Shows the login codes requested in the last 15 minutes (on this laptop there is no SMS: codes go to the API log).
cd /d "%~dp0"
docker compose -f docker-compose.laptop.yml logs --since 15m api 2>&1 | findstr /C:"LOGIN CODE"
if errorlevel 1 echo No login code in the last 15 minutes. Request one in the app first.
echo.
pause
