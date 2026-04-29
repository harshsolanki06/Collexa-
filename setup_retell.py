"""
setup_retell.py — Create Retell AI agent and show existing agents
"""
import httpx
import json
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load env
load_dotenv(Path(__file__).parent / "app" / ".env")

API_KEY = os.getenv("RETELL_API_KEY", "")
BASE_URL_ENV = os.getenv("BASE_URL", "http://localhost:8000")
COLLEGE_NAME = os.getenv("COLLEGE_NAME", "College")

if not API_KEY:
    print("❌ RETELL_API_KEY not set in app/.env")
    sys.exit(1)

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
}

def list_agents():
    """List existing agents."""
    r = httpx.get("https://api.retellai.com/list-agents", headers=HEADERS, timeout=15)
    print(f"List agents status: {r.status_code}")
    if r.status_code == 200:
        agents = r.json()
        print(f"Found {len(agents)} agent(s):")
        for a in agents:
            print(f"  • {a.get('agent_name', '?')}  |  id={a.get('agent_id', '?')}")
            eng = a.get("response_engine", {})
            print(f"    response_engine type: {eng.get('type', '?')}")
            if eng.get("type") == "custom-llm":
                print(f"    llm_websocket_url: {eng.get('llm_websocket_url', '?')}")
        return agents
    else:
        print(f"Error: {r.text}")
        return []

def create_agent():
    """Create a new agent with custom LLM websocket."""
    ws_url = BASE_URL_ENV.replace("https://", "wss://").replace("http://", "ws://") + "/llm-websocket"
    webhook_url = BASE_URL_ENV + "/retell-webhook"

    print(f"\nCreating agent...")
    print(f"  WebSocket URL: {ws_url}")
    print(f"  Webhook URL:   {webhook_url}")

    payload = {
        "response_engine": {
            "type": "custom-llm",
            "llm_websocket_url": ws_url,
        },
        "voice_id": "11labs-Adrian",
        "agent_name": f"{COLLEGE_NAME} AI Agent",
        "language": "en-IN",
        "webhook_url": webhook_url,
        "enable_backchannel": True,
        "responsiveness": 1.0,
        "interruption_sensitivity": 0.8,
        "end_call_after_silence_ms": 15000,
        "normalize_for_speech": True,
    }

    r = httpx.post(
        "https://api.retellai.com/create-agent",
        headers=HEADERS,
        json=payload,
        timeout=15,
    )
    print(f"\nCreate agent status: {r.status_code}")
    data = r.json()
    print(json.dumps(data, indent=2)[:2000])

    if r.status_code == 201:
        agent_id = data.get("agent_id", "")
        print(f"\n✅ Agent created! agent_id = {agent_id}")
        print(f"\n📋 Add this to your app/.env:")
        print(f"   RETELL_AGENT_ID={agent_id}")
        return agent_id
    else:
        print(f"\n❌ Failed to create agent")
        return None

if __name__ == "__main__":
    print("=" * 60)
    print("Retell AI Agent Setup")
    print("=" * 60)
    print(f"API Key: {API_KEY[:15]}...")
    print(f"BASE_URL: {BASE_URL_ENV}")
    print(f"College: {COLLEGE_NAME}")
    print()

    agents = list_agents()
    if agents:
        print(f"\nYou already have {len(agents)} agent(s). Creating a new one anyway...")

    agent_id = create_agent()
