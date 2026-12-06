# DocuFlow AI - publish this studio on a temporary public HTTPS URL.
#
# Usage (from the project root, after `npm run build` and with the backend running):
#     .\scripts\tunnel.ps1
#
# It uses a Cloudflare Quick Tunnel: free, no account, no domain.
# Read docs/DEPLOYMENT_PLAN.md sections 2 and 4 first:
#   * anyone with the URL can use your studio while it is open
#   * the hostname changes on every run and stops when this window closes

param(
    [int]$Port = 8000,
    [string]$AllowedEmail = ""
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) {
    Write-Host "cloudflared is not installed." -ForegroundColor Yellow
    Write-Host "Install it with:" -ForegroundColor Yellow
    Write-Host "  winget install --id Cloudflare.cloudflared -e" -ForegroundColor Cyan
    Write-Host "or download it from https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"
    exit 1
}

$health = "http://127.0.0.1:$Port/api/health"
try {
    $response = Invoke-RestMethod -Uri $health -TimeoutSec 5
    if ($response.status -ne "ok") { throw "unexpected health payload" }
    Write-Host "Backend healthy on port $Port (ffmpeg=$($response.ffmpeg))" -ForegroundColor Green
} catch {
    Write-Host "Backend is not answering on $health" -ForegroundColor Red
    Write-Host "Start it first:  cd backend ; uvicorn main:app --port $Port" -ForegroundColor Yellow
    exit 1
}

$dist = Join-Path (Split-Path -Parent $PSScriptRoot) "frontend\dist"
if (-not (Test-Path $dist)) {
    Write-Host "No frontend build found at $dist - run 'npm run build' in frontend\\ first," -ForegroundColor Yellow
    Write-Host "otherwise the tunnel will serve the API only." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Opening a public tunnel to http://127.0.0.1:$Port ..." -ForegroundColor Cyan
Write-Host "Share the https://<words>.trycloudflare.com URL printed below. Ctrl+C to stop."
Write-Host ""

if ($AllowedEmail) {
    cloudflared tunnel --url "http://127.0.0.1:$Port" --allowed-mail $AllowedEmail
} else {
    cloudflared tunnel --url "http://127.0.0.1:$Port"
}
