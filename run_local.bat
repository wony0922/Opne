@echo off
title Opne Launcher (local only)
cd /d "%~dp0"

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in your PATH.
    echo Please install Python and make sure to check "Add Python to PATH".
    echo.
    pause
    exit /b 1
)

python run.py --local
if %errorlevel% neq 0 (
    echo.
    echo [Notice] The program has exited with an error.
    pause
)
