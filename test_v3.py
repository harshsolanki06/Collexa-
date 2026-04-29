import asyncio
import httpx
from app.config import settings

async def synthesize(text, lang, speaker):
    headers = {
        "api-subscription-key": settings.SARVAM_API_KEY,
        "Content-Type": "application/json"
    }
    payload = {
        "text": text,
        "target_language_code": lang,
        "speaker": speaker,
        "model": "bulbul:v3",
        "pace": 1.1,
        "speech_sample_rate": 8000,
        "output_audio_codec": "wav",
        "enable_preprocessing": True
    }
    API_URL = "https://api.sarvam.ai/text-to-speech/stream"
    
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(API_URL, headers=headers, json=payload)
        response.raise_for_status()
        
        with open("test_v3_output.wav", "wb") as f:
            f.write(response.content)
            
        print(f"Success! Saved test_v3_output.wav: {len(response.content)} bytes.")

async def main():
    await synthesize("Hello! Welcome to Indira College.", "en-IN", "shubh")
    await synthesize("नमस्ते! इंदिरा कॉलेज में आपका स्वागत है।", "hi-IN", "shubh")

if __name__ == "__main__":
    asyncio.run(main())
