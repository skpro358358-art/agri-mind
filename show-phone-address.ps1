# Shows (and copies) the public https address of Agri Mind: open it in any browser (the website), or paste it in
# the phone app as its server. It changes when the tunnel restarts.
$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$log = docker compose -f docker-compose.laptop.yml logs tunnel 2>&1 | Out-String
$m = $log | Select-String -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" -AllMatches
if ($m) {
    $u = $m.Matches[-1].Value
    Write-Host "Agri Mind website (send this link; also the phone app's server address):"
    Write-Host "  $u" -ForegroundColor Green
    try { Set-Clipboard -Value $u; Write-Host "(copied to the clipboard)" } catch { }
} else {
    Write-Host "No tunnel address yet. Is Agri Mind running? Start it with start-agrimind.cmd, wait a minute, try again." -ForegroundColor Yellow
}
