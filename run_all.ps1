$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  COLLEXA — Full Stack Startup Script"    -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

# ── 1. Kill any existing cloudflared / uvicorn ─────────────────────────────
Write-Host "`n[1/5] Stopping existing processes..." -ForegroundColor Yellow
Get-Process -Name cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force
Get-Process -Name uvicorn    -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 1

# ── 2. Start cloudflared tunnel ────────────────────────────────────────────
Write-Host "[2/5] Starting Cloudflare tunnel..." -ForegroundColor Yellow
if (Test-Path "cloudflared.err.log") { Remove-Item "cloudflared.err.log" -Force }
if (Test-Path "cloudflared.log")     { Remove-Item "cloudflared.log"     -Force }

$cfArgs = "tunnel --url http://localhost:8000 --protocol http2 --edge-ip-version 4 --no-autoupdate"
$cfProc = Start-Process -FilePath ".\cloudflared.exe" `
    -ArgumentList $cfArgs `
    -RedirectStandardError  "cloudflared.err.log" `
    -RedirectStandardOutput "cloudflared.log" `
    -PassThru

Write-Host "  cloudflared PID: $($cfProc.Id)"

# ── 3. Wait for tunnel URL ─────────────────────────────────────────────────
Write-Host "[3/5] Waiting for tunnel URL (up to 30s)..." -ForegroundColor Yellow
$tunnelUrl = $null
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path "cloudflared.err.log") {
        $match = Select-String -Path "cloudflared.err.log" `
                               -Pattern 'https://[-a-z0-9]+\.trycloudflare\.com' `
                               -ErrorAction SilentlyContinue |
                 Select-Object -First 1
        if ($match) {
            $tunnelUrl = $match.Matches[0].Value
            break
        }
    }
}

if (-not $tunnelUrl) {
    Write-Host "  ERROR: Could not get tunnel URL. Check cloudflared.err.log" -ForegroundColor Red
    exit 1
}
Write-Host "  Tunnel URL: $tunnelUrl" -ForegroundColor Green

# ── 4. Update app/.env with new BASE_URL ──────────────────────────────────
Write-Host "[4/5] Updating app/.env BASE_URL..." -ForegroundColor Yellow
$envPath = Join-Path $root "app\.env"
$envContent = Get-Content $envPath -Raw
$envContent = $envContent -replace 'BASE_URL=https://[^\r\n]+', "BASE_URL=$tunnelUrl"
Set-Content -Path $envPath -Value $envContent -NoNewline
Write-Host "  BASE_URL set to: $tunnelUrl" -ForegroundColor Green

# ── 5. Start uvicorn ───────────────────────────────────────────────────────
Write-Host "[5/5] Starting FastAPI server..." -ForegroundColor Yellow
if (Test-Path "server.out.log") { Remove-Item "server.out.log" -Force }
if (Test-Path "server.err.log") { Remove-Item "server.err.log" -Force }

$uvArgs = "app.main:app --reload --host 0.0.0.0 --port 8000"
$uvProc = Start-Process -FilePath ".\.venv\Scripts\uvicorn.exe" `
    -ArgumentList $uvArgs `
    -RedirectStandardOutput "server.out.log" `
    -RedirectStandardError  "server.err.log" `
    -PassThru

Write-Host "  uvicorn PID: $($uvProc.Id)"

# Wait for server to be ready
Write-Host "  Waiting for server to be ready..." -ForegroundColor Yellow
$ready = $false
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Seconds 1
    try {
        $resp = Invoke-RestMethod -Uri "http://localhost:8000/health" -Method GET -TimeoutSec 2 -ErrorAction Stop
        if ($resp.status -eq "healthy") { $ready = $true; break }
    } catch {}
}

if (-not $ready) {
    Write-Host "  WARNING: Server may not be ready yet. Check server.err.log" -ForegroundColor Red
} else {
    Write-Host "  Server is ready!" -ForegroundColor Green
}

# ── 6. Patch existing Retell agent's LLM WebSocket URL ─────────────────
Write-Host "`n[BONUS] Syncing Retell agent LLM WebSocket URL..." -ForegroundColor Yellow
Start-Sleep -Seconds 2

$retellKey = (Get-Content $envPath | Select-String "^RETELL_API_KEY").ToString().Split("=",2)[1].Trim()
$agentId   = (Get-Content $envPath | Select-String "^RETELL_AGENT_ID").ToString().Split("=",2)[1].Trim()
$wsUrl     = ($tunnelUrl -replace "https://","wss://") + "/llm-websocket"
$hookUrl   = "$tunnelUrl/retell-webhook"

if ($agentId -and $retellKey) {
    # Use Python/httpx — more reliable than PowerShell Invoke-WebRequest for PATCH
    $pyScript = @"
import asyncio, httpx
async def go():
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.patch(
            'https://api.retellai.com/update-agent/$agentId',
            headers={'Authorization':'Bearer $retellKey','Content-Type':'application/json'},
            json={'response_engine':{'type':'custom-llm','llm_websocket_url':'$wsUrl'},'webhook_url':'$hookUrl'}
        )
        d = r.json()
        ws = d.get('response_engine',{}).get('llm_websocket_url','?')
        print(f'Status:{r.status_code} WS:{ws}')
asyncio.run(go())
"@
    try {
        $result = & ".\.venv\Scripts\python.exe" -c $pyScript 2>&1
        if ($result -match "Status:200") {
            Write-Host "  ✓ Agent $agentId synced!" -ForegroundColor Green
            Write-Host "  ✓ WS URL: $wsUrl" -ForegroundColor Green
        } else {
            Write-Host "  WARNING: $result" -ForegroundColor Red
        }
    } catch {
        Write-Host "  Could not sync agent: $_" -ForegroundColor Red
    }
} else {
    Write-Host "  RETELL_AGENT_ID or RETELL_API_KEY not set in .env" -ForegroundColor Red
}

# ── DONE ───────────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  ALL SYSTEMS GO!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  COLLEXA UI    : http://localhost:8000/collexa" -ForegroundColor White
Write-Host "  API Docs      : http://localhost:8000/docs"    -ForegroundColor White
Write-Host "  Public Tunnel : $tunnelUrl"                    -ForegroundColor White
Write-Host "  LLM WebSocket : $($tunnelUrl -replace 'https://','wss://')/llm-websocket/{call_id}" -ForegroundColor White
Write-Host ""
Write-Host "  ✓ cloudflared PID $($cfProc.Id)" -ForegroundColor Green
Write-Host "  ✓ uvicorn     PID $($uvProc.Id)" -ForegroundColor Green
Write-Host ""
Write-Host "Press Ctrl+C or close this window to stop." -ForegroundColor DarkGray

# Keep script alive
while ($true) { Start-Sleep -Seconds 30 }
