import asyncio
from app.services.tts import tts_service

async def main():
    text = "Hello! Welcome to Indira College. I am your AI assistant."
    lang = "en-IN"
    
    print(f"Synthesizing stable for: '{text}' in {lang}")
    result = await tts_service.synthesize_stable(text, lang)
    if result:
        print(f"Success! Saved to {result}")
    else:
        print("Failed! synthesize_stable returned None.")

if __name__ == "__main__":
    asyncio.run(main())
