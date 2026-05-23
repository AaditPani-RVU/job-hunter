@echo off
title Job Hunter
echo ================================================
echo   Job Hunter - Starting up...
echo ================================================
echo.

cd /d %~dp0

REM Activate venv if it exists
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
    echo [OK] Virtual environment activated
) else (
    echo [WARN] No venv found — using system Python
)

echo.
echo [1/2] Starting Python API on http://localhost:5000 ...
start "Job Hunter API" cmd /k "cd /d %~dp0 && python api/main.py"

timeout /t 3 /nobreak > nul

echo [2/2] API is up.
echo.
echo ================================================
echo  Next steps:
echo   1. Open n8n at http://localhost:5678
echo      (or: docker-compose up -d)
echo   2. Import n8n/workflow.json
echo   3. Add Telegram Bot credentials in n8n
echo   4. Activate the workflow
echo ================================================
echo.
echo  To test the pipeline now, run:
echo    curl -X POST http://localhost:5000/run-pipeline
echo.
pause
