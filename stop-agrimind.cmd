@echo off
REM Double-click to stop Agri Mind. Data is kept; start again with start-agrimind.cmd
cd /d "%~dp0"
docker compose -f docker-compose.laptop.yml stop
pause
