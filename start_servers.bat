@echo off
REM Automated BI Dashboard - Quick Start Script
REM This script starts both backend and frontend servers

echo ========================================
echo Automated BI Dashboard - Starting Up
echo ========================================
echo.

REM Check if venv is activated
if not exist "venv\Scripts\activate.bat" (
    echo Error: Virtual environment not found!
    echo Please ensure you're in the project root directory
    pause
    exit /b 1
)

REM Activate virtual environment and start backend
echo Starting Backend Server (Flask on port 5455)...
start "BI Dashboard Backend" cmd /k "venv\Scripts\activate.bat && cd backend && python app.py"

REM Wait a moment for backend to start
timeout /t 3 /nobreak

REM Start frontend dev server
echo Starting Frontend Server (Vite on port 5174)...
start "BI Dashboard Frontend" cmd /k "cd frontend && npm run dev"

echo.
echo ========================================
echo Servers Starting...
echo ========================================
echo.
echo Backend:  http://localhost:5455
echo Frontend: http://localhost:5174
echo.
echo Application will be ready in ~10 seconds
echo Press Ctrl+C in either window to stop
echo.
pause
