@echo off
title YouTube DL Server
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo First run: creating the Python environment...
    py -m venv .venv
    if errorlevel 1 (
        echo Could not create the environment. Make sure Python 3.11+ is installed.
        pause
        exit /b 1
    )
)

echo Checking dependencies...
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 (
    echo Could not install dependencies. Check your internet connection.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" start_server.py
echo.
echo The server stopped.
pause
