@echo off
chcp 65001 >nul
title AgriTech Disease Monitoring Dashboard
cls

echo +----------------------------------------------------------+
echo ^|      AgriTech Disease Monitoring Dashboard               ^|
echo ^|      Store ^& Forward IoT Architecture                    ^|
echo +----------------------------------------------------------+
echo.

:: Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.8+ from https://python.org
    pause
    exit /b 1
)

echo [1/3] Python found:
python --version
echo.

:: Install dependencies
echo [2/3] Installing dependencies from requirements.txt...
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)
echo [OK] Dependencies installed.
echo.

:: Initialize database and start server
echo [3/3] Starting Flask server...
echo.
echo -----------------------------------------------
echo  Dashboard URL: http://localhost:5000
echo  API Endpoint:  http://localhost:5000/api/disease-log
echo -----------------------------------------------
echo.
echo Press Ctrl+C to stop the server.
echo.

:: Open browser after short delay
start /b cmd /c "timeout /t 3 /nobreak >nul && start http://localhost:5000"

:: Start the Flask application
python app.py

:: Keep window open if server crashes
echo.
echo Server stopped.
pause
