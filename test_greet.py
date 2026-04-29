import asyncio
from app.services.tts import tts_service
from app.config import settings
from app.routers.voice import GREETING

async def main():
    college = settings.COLLEGE_NAME
    for lang in ["en-IN", "hi-IN", "mr-IN"]:
        greeting_text = GREETING.get(lang, GREETING["en-IN"]).format(college=college)
        print(f"Testing {lang}: {greeting_text}")
        res = await tts_service.synthesize_stable(greeting_text, lang)
        print(f"Result {lang}: {res}")

if __name__ == "__main__":
    asyncio.run(main())
