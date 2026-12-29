@echo off
setlocal enabledelayedexpansion
title SupplyOS — AI Warehouse & Logistics Intelligence

cd /d "%~dp0"

echo ==================================================
echo   SupplyOS - Starting Backend ^& Frontend
echo ==================================================

if not exist "backend\.venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment...
    where uv >nul 2>nul
    if %errorlevel%==0 (
        uv venv --python 3.12 backend\.venv
        uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements.txt
    ) else (
        where py >nul 2>nul
        if %errorlevel%==0 (
            py -3.12 -m venv backend\.venv 2>nul || py -3.11 -m venv backend\.venv 2>nul || py -3.10 -m venv backend\.venv 2>nul || py -m venv backend\.venv
        ) else (
            python -m venv backend\.venv
        )
        backend\.venv\Scripts\pip install -r backend\requirements.txt
    )
)

set "PKG_MGR=npm"
where pnpm >nul 2>nul
if %errorlevel%==0 (
    set "PKG_MGR=pnpm"
)

if not exist "frontend\node_modules" (
    echo [2/4] Installing frontend dependencies with %PKG_MGR%...
    pushd frontend
    call %PKG_MGR% install
    popd
)

if not exist "backend\data\supplyos.db" (
    echo [3/4] Initializing demo SQLite database...
    pushd backend
    .venv\Scripts\python.exe init_demo.py
    popd
)

echo [4/4] Launching SupplyOS API (port 8000) and UI (port 5173)...
start "SupplyOS Backend" cmd /k "cd /d "%~dp0backend" && .venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000"
timeout /t 3 /nobreak >nul
start "SupplyOS Frontend" cmd /k "cd /d "%~dp0frontend" && %PKG_MGR% run dev"
timeout /t 3 /nobreak >nul
start http://127.0.0.1:5173

echo SupplyOS is running at http://127.0.0.1:5173 (API Docs: http://127.0.0.1:8000/docs)
endlocal
