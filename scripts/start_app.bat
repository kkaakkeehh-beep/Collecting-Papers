@echo off
chcp 65001 > nul
cd /d "%~dp0.."

echo ========================================
echo  Collecting Papers - ローカル起動
echo ========================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/2] 仮想環境 ^(.venv^) を作成しています...
    where py >nul 2>&1
    if %errorlevel%==0 (
        py -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 (
        echo [ERROR] Python が見つかりません。Python 3.9+ をインストールしてください。
        pause
        exit /b 1
    )
    echo [2/2] 依存パッケージをインストールしています...
    ".venv\Scripts\pip.exe" install -r requirements.txt
)

echo Streamlit アプリを起動します...
".venv\Scripts\streamlit.exe" run app.py
pause
