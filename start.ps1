$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  SupplyOS - Starting Backend & Frontend" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

$BackendVenvPy = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $BackendVenvPy)) {
    Write-Host "[1/4] Creating Python environment..." -ForegroundColor Yellow
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv venv --python 3.12 (Join-Path $Root "backend\.venv")
        uv pip install --python $BackendVenvPy -r (Join-Path $Root "backend\requirements.txt")
    } else {
        python -m venv (Join-Path $Root "backend\.venv")
        & (Join-Path $Root "backend\.venv\Scripts\pip.exe") install -r (Join-Path $Root "backend\requirements.txt")
    }
}

if (-not (Test-Path (Join-Path $Root "frontend\node_modules"))) {
    Write-Host "[2/4] Installing frontend dependencies..." -ForegroundColor Yellow
    Push-Location (Join-Path $Root "frontend")
    npm install
    Pop-Location
}

if (-not (Test-Path (Join-Path $Root "backend\data\supplyos.db"))) {
    Write-Host "[3/4] Initializing demo SQLite database..." -ForegroundColor Yellow
    Push-Location (Join-Path $Root "backend")
    & $BackendVenvPy init_demo.py
    Pop-Location
}

Write-Host "[4/4] Starting FastAPI (http://127.0.0.1:8000) and Vite (http://127.0.0.1:5173)..." -ForegroundColor Green

$backendProc = Start-Process -FilePath (Join-Path $Root "backend\.venv\Scripts\uvicorn.exe") `
    -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory (Join-Path $Root "backend") `
    -PassThru

$frontendProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev" `
    -WorkingDirectory (Join-Path $Root "frontend") `
    -PassThru

Start-Sleep -Seconds 3
Start-Process "http://127.0.0.1:5173"

Write-Host "Press Ctrl+C to stop both SupplyOS servers." -ForegroundColor Yellow
try {
    Wait-Process -Id $backendProc.Id, $frontendProc.Id
} finally {
    if (-not $backendProc.HasExited) { Stop-Process -Id $backendProc.Id -Force }
    if (-not $frontendProc.HasExited) { Stop-Process -Id $frontendProc.Id -Force }
}
