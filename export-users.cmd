@echo off
REM Double-click: saves everyone who signed up to reports\users.csv (open with Excel) and shows a summary.
REM The file has email IDs: keep it private. Message only people with updates_opt_in = True.
cd /d "%~dp0"
docker compose -f docker-compose.laptop.yml exec -T api python -m app.users export /srv/reports/users.csv
docker compose -f docker-compose.laptop.yml exec -T api python -m app.users summary
echo.
echo Saved to %~dp0reports\users.csv
pause
