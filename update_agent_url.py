"""Update the Retell agent's WebSocket URL to the current tunnel."""
import httpx
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / "app" / ".env")

API_KEY = os.getenv("RETELL_API_KEY")
AGENT_ID = os.getenv("RETELL_AGENT_ID")
BASE_URL = os.getenv("BASE_URL")

ws_url = BASE_URL.replace("https://", "wss://").replace("http://", "ws://") + "/llm-websocket"
webhook_url = BASE_URL + "/retell-webhook"

print(f"Agent ID:      {AGENT_ID}")
print(f"New WS URL:    {ws_url}")
print(f"New Webhook:   {webhook_url}")

r = httpx.patch(
    f"https://api.retellai.com/update-agent/{AGENT_ID}",
    headers={
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    },
    json={
        "response_engine": {
            "type": "custom-llm",
            "llm_websocket_url": ws_url,
        },
        "webhook_url": webhook_url,
    },
    timeout=15,
)

print(f"\nStatus: {r.status_code}")
if r.status_code == 200:
    data = r.json()
    eng = data.get("response_engine", {})
    print(f"✅ Agent updated!")
    print(f"   WSS URL: {eng.get('llm_websocket_url', '?')}")
    print(f"   Webhook: {data.get('webhook_url', '?')}")
else:
    print(f"❌ Error: {r.text}")
