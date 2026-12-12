@echo off
setlocal
cd /d "%~dp0"
set PYTHONPATH=%CD%;%PYTHONPATH%

echo Starting Dota 2 Helper...
python -m src.main %*
if %ERRORLEVEL% EQU 0 goto :eof

echo.
echo Trying py launcher...
py -m src.main %*
if %ERRORLEVEL% EQU 0 goto :eof

echo.
echo ====================================================================
echo Could not start Dota 2 Helper.
echo Installing requirements (using modern pygame-ce wheels)...
echo ====================================================================
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    py -m pip install -r requirements.txt
)

echo.
echo Retrying launch...
python -m src.main %*
if errorlevel 1 (
    py -m src.main %*
)

if errorlevel 1 (
    echo.
    echo Launch failed. Please check the error message above.
    pause
)
