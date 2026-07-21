@echo off
title COLLEXA TUNNEL  
cd /d "C:\Users\solan\Downloads\ai-calling-agent-backend-recommended\ai-calling-agent-backend-recommended"
echo Starting Cloudflare Tunnel...
cloudflared.exe tunnel --url http://localhost:8000
echo.
echo TUNNEL STOPPED. Press any key to exit.
pause
