# Writes a status report to laptop-data\status.txt (and shows it): containers, recent job log, errors, write test.
$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$c = @("compose", "-f", "docker-compose.laptop.yml")
$out = "laptop-data\status.txt"
New-Item -ItemType Directory -Force -Path "laptop-data" | Out-Null
& {
    "== Agri Mind status  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    "== docker"; docker version --format "server {{.Server.Version}}" 2>&1
    "== containers"; docker @c ps -a 2>&1
    "== jobs log (last 80 lines)"; docker @c logs --tail 80 jobs 2>&1
    "== api errors (last 24h)"; docker @c logs --since 24h api 2>&1 | Select-String -Pattern "Error|Traceback|Exception" | Select-Object -Last 40
    "== website -> server check"; docker @c exec -T web wget -qO- "http://api:8000/v1/markets?state=MH&limit=3" 2>&1 | Select-Object -First 3
    "== api log (last 40 lines)"; docker @c logs --tail 40 api 2>&1
    "== migrate log (last 20 lines)"; docker @c logs --tail 20 migrate 2>&1
    "== tunnel log (last 15 lines)"; docker @c logs --tail 15 tunnel 2>&1
    "== write test from the app container"
    docker @c exec -T api sh -c "id; touch /srv/reports/.writetest && echo reports-writable; touch /srv/backend/data/raw/.writetest && echo raw-writable; ls -la /srv/reports | head -5" 2>&1
    "== database"
    docker @c exec -T db psql -U agrimind -d agrimind -tAc "select 'prices', max(price_date), count(*) from mkt.market_prices union all select 'forecasts', max(issue_date)::date, count(*) from ml.forecasts union all select 'runs', max(started_at)::date, count(*) from raw.ingestion_runs" 2>&1
    docker @c exec -T db psql -U agrimind -d agrimind -tAc "select flow_name, status, started_at::timestamp(0), left(coalesce(error,''),160) from raw.ingestion_runs order by started_at desc limit 8" 2>&1
} *>&1 | Out-String -Width 220 | Tee-Object -FilePath $out
Write-Host "`nSaved to $out"
