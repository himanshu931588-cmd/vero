@echo off
title Vero v2.2 — Misinformation Detection Platform
cd /d "%~dp0"

echo ====================================================
echo   Starting Vero — Misinformation Detection Platform
echo ====================================================

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not on PATH.
    echo Please install Python 3.10+ from https://www.python.org/
    pause
    exit /b 1
)

if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [INFO] Created .env from .env.example
    )
)

python -c "import fastapi, uvicorn, PIL, bs4, httpx" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing dependencies from requirements.txt...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Dependency installation failed.
        pause
        exit /b 1
    )
)

echo [INFO] Launching Vero at http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
python run.py
pause
