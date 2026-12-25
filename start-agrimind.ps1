# Agri Mind on this laptop: start everything, restoring the database the first time.
# Run from this folder:  right-click > "Run with PowerShell", or in PowerShell:  .\start-agrimind.ps1
# Safe to run again at any time; it only restores when the database is empty.
$ErrorActionPreference = "Continue"   # native docker errors are checked via $LASTEXITCODE
Set-Location -Path $PSScriptRoot
$compose = @("compose", "-f", "docker-compose.laptop.yml")

function Step($msg) { Write-Host "`n== $msg" -ForegroundColor Cyan }

Step "Checking Docker"
docker version --format "{{.Server.Version}}" *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker isn't running. Install Docker Desktop (https://www.docker.com/products/docker-desktop/), start it, wait for 'Engine running', then run this script again." -ForegroundColor Yellow
    exit 1
}
if (-not (Test-Path ".env")) { Write-Host ".env is missing from this folder." -ForegroundColor Yellow; exit 1 }
New-Item -ItemType Directory -Force -Path "laptop-data\raw", "laptop-data\backups" | Out-Null

Step "Starting the database"
docker @compose up -d db
for ($i = 0; $i -lt 60; $i++) {
    $state = docker @compose ps db --format "{{.Health}}"
    if ($state -match "healthy") { break }
    Start-Sleep -Seconds 3
}
if ($state -notmatch "healthy") { Write-Host "The database didn't become ready. Check: docker compose -f docker-compose.laptop.yml logs db" -ForegroundColor Yellow; exit 1 }

$hasData = (docker @compose exec -T db psql -U agrimind -d agrimind -tAc "SELECT to_regclass('mkt.market_prices') IS NOT NULL").Trim()
if ($hasData -ne "t") {
    if (-not (Test-Path "laptop-data\agrimind.dump")) { Write-Host "Database is empty and laptop-data\agrimind.dump is missing." -ForegroundColor Yellow; exit 1 }
    Step "First run: restoring prices, weather, exports and forecasts (a few minutes)"
    docker @compose cp "laptop-data\agrimind.dump" db:/tmp/agrimind.dump
    docker @compose exec -T db pg_restore --no-owner --no-privileges -U agrimind -d agrimind /tmp/agrimind.dump
    if ($LASTEXITCODE -ne 0) { Write-Host "Restore reported errors (see above)." -ForegroundColor Yellow; exit 1 }
    docker @compose exec -T db rm -f /tmp/agrimind.dump | Out-Null
    $n = (docker @compose exec -T db psql -U agrimind -d agrimind -tAc "SELECT count(*) FROM mkt.market_prices").Trim()
    Write-Host "Restored $n price rows."
}

Step "Building and starting the API, daily jobs and backups (first build takes several minutes)"
docker @compose up -d --build
docker @compose restart web | Out-Null    # picks up website/config changes and the api's new address
if ($LASTEXITCODE -ne 0) { exit 1 }

Step "Waiting for the API"
$ok = $false
for ($i = 0; $i -lt 40; $i++) {
    try { $r = Invoke-RestMethod -Uri "http://localhost:8000/health" -TimeoutSec 3; $ok = $true; break } catch { Start-Sleep -Seconds 3 }
}
docker @compose ps
if ($ok) {
    Write-Host "`nAgri Mind is running. App: http://localhost:8081   API: http://localhost:8000/docs" -ForegroundColor Green
    Write-Host "Daily jobs: 21:15 MSAMB prices, 05:15-06:00 weather, scoring, forecasts; Sundays 01:30 backtest."
    Write-Host "If the laptop was off at those times, missed jobs run when it's back on."
    Write-Host "Job log:  docker compose -f docker-compose.laptop.yml logs -f jobs"
    Step "Public website address (send this link; the phone app uses it too)"
    $url = $null
    for ($i = 0; $i -lt 30 -and -not $url; $i++) {
        $m = (docker @compose logs tunnel 2>&1 | Out-String) | Select-String -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" -AllMatches
        if ($m) { $url = $m.Matches[-1].Value } else { Start-Sleep -Seconds 2 }
    }
    if ($url) {
        Write-Host "  $url" -ForegroundColor Green
        try { Set-Clipboard -Value $url; Write-Host "  (copied to the clipboard)" } catch { }
    } else {
        Write-Host "  Tunnel not ready yet. Double-click show-phone-address.cmd in a minute." -ForegroundColor Yellow
    }
} else {
    Write-Host "The API didn't answer yet. Check: docker compose -f docker-compose.laptop.yml logs api" -ForegroundColor Yellow
}
