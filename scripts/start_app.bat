@echo off
setlocal
cd /d "%~dp0.."

if exist ".venv\Scripts\streamlit.exe" goto :RUN_APP

echo ========================================
echo  Collecting Papers - First-Time Setup
echo ========================================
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
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "launch_desktop.py"
) else (
    ".venv\Scripts\python.exe" "launch_desktop.py"
)
exit /b 0
