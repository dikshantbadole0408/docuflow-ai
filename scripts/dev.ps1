# DocuFlow AI - start backend and frontend together (Windows PowerShell)
# Usage:  .\scripts\dev.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

if (-not (Test-Path "$root\.venv\Scripts\python.exe")) {
    Write-Host "Virtual environment missing. Run:" -ForegroundColor Yellow
    Write-Host "  python -m venv .venv"
    Write-Host "  .\.venv\Scripts\Activate.ps1"
    Write-Host "  pip install -r backend\requirements.txt"
    exit 1
}

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "WARNING: ffmpeg is not on PATH - rendering will not work." -ForegroundColor Yellow
}

Write-Host "Starting backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process -FilePath "$root\.venv\Scripts\python.exe" `
    -ArgumentList "-m","uvicorn","main:app","--reload","--port","8000" `
    -WorkingDirectory "$root\backend"

Start-Sleep -Seconds 3

Write-Host "Starting frontend on http://localhost:3000 ..." -ForegroundColor Cyan
Start-Process -FilePath "npm" -ArgumentList "run","dev" -WorkingDirectory "$root\frontend"

Write-Host ""
Write-Host "Backend:  http://127.0.0.1:8000/docs" -ForegroundColor Green
Write-Host "Frontend: http://localhost:3000" -ForegroundColor Green
Write-Host "Close this window to leave the servers running, or stop them with:" -ForegroundColor DarkGray
Write-Host "  Get-Process python,node | Where-Object { `$_.Path -like '*DocuFlowAI*' } | Stop-Process"
