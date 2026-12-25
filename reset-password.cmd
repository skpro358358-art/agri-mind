@echo off
REM A user forgot their password: type their email ID, and this prints a new temporary password.
REM Give it to them by phone or in person; they can change it in the app (Settings, Change password).
cd /d "%~dp0"
set /p WHO=User's email ID: 
docker compose -f docker-compose.laptop.yml exec -T api python -m app.users reset-password "%WHO%"
pause
