@echo off
title FAS — Face Attendance System
color 0B

echo ==========================================
echo     FACE ATTENDANCE SYSTEM — LAUNCHER
echo ==========================================
echo.

:: 1. Start FastAPI server in new window
echo [1/3] Starting web server...
start "FAS_SERVER" cmd /k "python main.py"

:: 2. Wait for server to come up
timeout /t 3 >nul

:: 3. Open browser
echo [2/3] Opening dashboard...
start http://localhost:8000

:: 4. Note — face engine runs inside FastAPI now.
::    Session is started from the web UI.
echo [3/3] Done! Control sessions from the browser.
echo.
echo  Dashboard : http://localhost:8000
echo  Session   : http://localhost:8000/session
echo  Register  : http://localhost:8000/register
echo  Directory : http://localhost:8000/directory
echo  Records   : http://localhost:8000/records
echo.
echo Press Ctrl+C in the server window to stop.
pause
