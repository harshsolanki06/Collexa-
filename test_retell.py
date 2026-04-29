# -*- coding: utf-8 -*-
"""
test_retell.py - Quick Retell AI health check
Verifies:
  1. API key is valid (list agents)
  2. Configured agent exists and is reachable
  3. Agent's WebSocket URL matches our BASE_URL
"""
import sys
import os

# Force UTF-8 output on Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import httpx
from pathlib import Path
from dotenv import load_dotenv

# Load env (same order as app/config.py)
load_dotenv(Path(__file__).parent / "app" / ".env")
load_dotenv(Path(__file__).parent / ".env")

API_KEY = os.getenv("RETELL_API_KEY", "")
AGENT_ID = os.getenv("RETELL_AGENT_ID", "")
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
}

print("=" * 60)
print("  Retell AI Integration Health Check")
print("=" * 60)

# -- 1. Check API Key --
print(f"\n[CONFIG]")
print(f"  API Key:    {API_KEY[:20]}..." if API_KEY else "  API Key:    [X] NOT SET")
print(f"  Agent ID:   {AGENT_ID}" if AGENT_ID else "  Agent ID:   [X] NOT SET")
print(f"  BASE_URL:   {BASE_URL}")

if not API_KEY:
    print("\n[X] RETELL_API_KEY is not set in app/.env. Cannot continue.")
    sys.exit(1)

# -- 2. Test API connectivity - list agents --
print(f"\n[TEST 1] API Connectivity (list agents)...")
try:
    r = httpx.get("https://api.retellai.com/list-agents", headers=HEADERS, timeout=15)
    if r.status_code == 200:
        agents = r.json()
        print(f"  [OK] API key is valid! Found {len(agents)} agent(s):")
        for a in agents:
            agent_name = a.get("agent_name", "Unnamed")
            agent_id = a.get("agent_id", "?")
            eng = a.get("response_engine", {})
            ws_url = eng.get("llm_websocket_url", "N/A") if eng.get("type") == "custom-llm" else "N/A"
            print(f"    - {agent_name}")
            print(f"      ID:   {agent_id}")
            print(f"      Type: {eng.get('type', '?')}")
            if ws_url != "N/A":
                print(f"      WS:   {ws_url}")
    elif r.status_code == 401:
        print(f"  [X] API key is INVALID (401 Unauthorized)")
        print(f"  Response: {r.text[:300]}")
        sys.exit(1)
    else:
        print(f"  [!] Unexpected status: {r.status_code}")
        print(f"  Response: {r.text[:300]}")
except httpx.ConnectError as e:
    print(f"  [X] Cannot connect to Retell API: {e}")
    sys.exit(1)
except Exception as e:
    print(f"  [X] Error: {e}")
    sys.exit(1)

# -- 3. Verify configured agent --
if AGENT_ID:
    print(f"\n[TEST 2] Verify Agent ({AGENT_ID})...")
    try:
        r = httpx.get(
            f"https://api.retellai.com/get-agent/{AGENT_ID}",
            headers=HEADERS,
            timeout=15,
        )
        if r.status_code == 200:
            agent = r.json()
            print(f"  [OK] Agent found!")
            print(f"    Name:     {agent.get('agent_name', '?')}")
            print(f"    Language:  {agent.get('language', '?')}")
            print(f"    Voice:    {agent.get('voice_id', '?')}")
            eng = agent.get("response_engine", {})
            print(f"    Engine:   {eng.get('type', '?')}")
            ws_url = eng.get("llm_websocket_url", "")
            print(f"    WS URL:   {ws_url}")
            webhook = agent.get("webhook_url", "")
            print(f"    Webhook:  {webhook}")

            # Check if WS URL matches our BASE_URL
            expected_ws = BASE_URL.replace("https://", "wss://").replace("http://", "ws://") + "/llm-websocket"
            if ws_url and expected_ws in ws_url:
                print(f"\n  [OK] WebSocket URL matches current BASE_URL")
            elif ws_url:
                print(f"\n  [!] WebSocket URL MISMATCH!")
                print(f"    Agent WS:   {ws_url}")
                print(f"    Expected:   {expected_ws}")
                print(f"    -> Run update_agent_url.py to fix if tunnel URL changed.")
            else:
                print(f"\n  [!] No WebSocket URL configured on agent")
        elif r.status_code == 404:
            print(f"  [X] Agent NOT FOUND (404) - may have been deleted")
            print(f"  -> Run POST /retell-setup to create a new agent")
        else:
            print(f"  [!] Unexpected status: {r.status_code}")
            print(f"  Response: {r.text[:300]}")
    except Exception as e:
        print(f"  [X] Error: {e}")
else:
    print(f"\n[TEST 2] Skipped - no RETELL_AGENT_ID configured")

# -- 4. Test web call creation --
if AGENT_ID:
    print(f"\n[TEST 3] Create a test web call...")
    try:
        r = httpx.post(
            "https://api.retellai.com/v2/create-web-call",
            headers=HEADERS,
            json={"agent_id": AGENT_ID},
            timeout=15,
        )
        if r.status_code == 201:
            data = r.json()
            print(f"  [OK] Web call created successfully!")
            print(f"    Call ID:      {data.get('call_id', '?')}")
            print(f"    Access Token: {str(data.get('access_token', '?'))[:40]}...")
        else:
            print(f"  [X] Failed to create web call: {r.status_code}")
            print(f"  Response: {r.text[:500]}")
    except Exception as e:
        print(f"  [X] Error: {e}")

# -- Summary --
print(f"\n{'=' * 60}")
print(f"  SUMMARY")
print(f"{'=' * 60}")
print(f"  API Key:  {'[OK] Valid' if API_KEY else '[X] Missing'}")
print(f"  Agent:    {'[OK] Configured' if AGENT_ID else '[X] Not set'}")
print(f"\n  Next steps:")
print(f"    1. Start server:   python -m app.run")
print(f"    2. Start tunnel:   .\\start-tunnel.ps1")
print(f"    3. Open test page: {BASE_URL}/test-call")
print(f"    4. Or call the Retell phone number linked to your agent")
print()
