@echo off
title COLLEXA - AI Calling Agent
cd /d "C:\Users\solan\Downloads\ai-calling-agent-backend-recommended\ai-calling-agent-backend-recommended"
echo ================================================
echo   COLLEXA - AI Calling Agent
echo   Do NOT close this window!
echo ================================================
echo.

:: Start tunnel in background
echo [1/2] Starting Cloudflare Tunnel...
start "COLLEXA-TUNNEL" cmd /k cloudflared.exe tunnel --url http://localhost:8000
timeout /t 18 /nobreak > nul

:: Start server in background  
echo [2/2] Starting FastAPI Server...
start "COLLEXA-SERVER" cmd /k .venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
timeout /t 12 /nobreak > nul

echo.
echo ================================================
echo   COLLEXA IS LIVE!
echo   Open: http://localhost:8000/collexa
echo ================================================
echo.
echo Keep this window AND both other windows open.
pause
