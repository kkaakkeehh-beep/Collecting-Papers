@echo off
setlocal
cd /d "%~dp0.."

echo ========================================
echo  Collecting Papers - Local Launcher
echo ========================================

if exist ".venv\Scripts\streamlit.exe" goto :RUN_APP

echo [1/2] Creating Python virtual environment (.venv)...
where py >nul 2>&1
if %errorlevel%==0 (
    py -m venv .venv
) else (
    python -m venv .venv
)

if not exist ".venv\Scripts\pip.exe" (
    echo [ERROR] Failed to create virtual environment. Please install Python 3.9+.
    pause
    exit /b 1
)

echo [2/2] Installing dependencies from requirements.txt...
".venv\Scripts\pip.exe" install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

:RUN_APP
echo Starting Streamlit app...
".venv\Scripts\streamlit.exe" run app.py
pause
