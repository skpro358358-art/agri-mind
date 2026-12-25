@echo off
REM Gives your own account admin rights (admin pages, user list in the API). Create your account in the app first.
cd /d "%~dp0"
set /p WHO=Your email ID: 
docker compose -f docker-compose.laptop.yml exec -T api python -m app.users make-admin "%WHO%"
pause
