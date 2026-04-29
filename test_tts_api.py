"""Quick test of Sarvam TTS API format"""
import httpx
import base64
import json

API_KEY = "sk_6hlfc2rb_MD8zBOniZxZBFZceSSYYkZkm"

payload = {
    "inputs": ["Hello! Welcome to Indira College. I am your AI assistant."],
    "target_language_code": "en-IN",
    "speaker": "maya",
    "model": "bulbul:v1",
    "enable_preprocessing": True,
    "speech_sample_rate": 8000,
    "pitch": 0,
    "pace": 1.0,
    "loudness": 1.5,
}

print("Testing Sarvam TTS API...")
print(f"Payload: {json.dumps(payload, indent=2)}\n")

resp = httpx.post(
    "https://api.sarvam.ai/text-to-speech",
    headers={
        "api-subscription-key": API_KEY,
        "Content-Type": "application/json",
    },
    json=payload,
    timeout=30,
)

print(f"Status: {resp.status_code}")
print(f"Headers: {dict(resp.headers)}")
print(f"Response (first 500 chars): {resp.text[:500]}")

if resp.status_code == 200:
    data = resp.json()
    audios = data.get("audios", [])
    if audios:
        audio_bytes = base64.b64decode(audios[0])
        with open("test_tts_output.wav", "wb") as f:
            f.write(audio_bytes)
        print(f"\n✅ SUCCESS! Audio saved to test_tts_output.wav ({len(audio_bytes)} bytes)")
    else:
        print(f"\n❌ No audios in response. Full response: {data}")
else:
    print(f"\n❌ FAILED with status {resp.status_code}")
