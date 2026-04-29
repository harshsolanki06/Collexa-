import asyncio
import base64
from app.services.tts import tts_service, SPEAKER_MAP
from app.config import settings

async def main():
    print(f"API Key present: {bool(settings.SARVAM_API_KEY)}")
    print(f"Client initialised: {bool(tts_service.client)}")
    
    text = "Hello! Welcome to Indira College. I am your AI assistant."
    lang = "en-IN"
    
    print(f"Synthesizing: '{text}' for {lang}")
    result = await tts_service.synthesize(text, lang)
    if result:
        print(f"Success! Got {len(result)} bytes of audio.")
    else:
        print("Failed! synthesize returned None.")

if __name__ == "__main__":
    asyncio.run(main())
