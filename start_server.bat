@echo off
title COLLEXA SERVER
cd /d "C:\Users\solan\Downloads\ai-calling-agent-backend-recommended\ai-calling-agent-backend-recommended"
set PYTHONIOENCODING=utf-8
echo Starting COLLEXA Server...
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
echo.
echo SERVER STOPPED. Press any key to exit.
pause
