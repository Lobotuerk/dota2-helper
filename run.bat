@echo off
setlocal
cd /d "%~dp0"
set PYTHONPATH=%CD%;%PYTHONPATH%
echo Starting Dota 2 Helper...
python -m src.main %*
if errorlevel 1 (
    echo.
    echo Python command failed, trying py launcher...
    py -m src.main %*
)
if errorlevel 1 (
    echo.
    echo Error: Could not launch Dota 2 Helper.
    echo Please make sure Python is installed, added to PATH, and requirements are installed:
    echo   pip install -r requirements.txt
    pause
)
