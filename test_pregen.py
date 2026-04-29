import asyncio
import logging
from app.routers.voice import pre_generate_static_audio
from app.db import init_models

logging.basicConfig(level=logging.INFO)

async def main():
    await init_models()
    await pre_generate_static_audio()

if __name__ == "__main__":
    asyncio.run(main())
