import asyncio
from app.db import AsyncSessionLocal, init_models
from app.models import FAQ
from sqlalchemy.future import select

async def main():
    await init_models()
    async with AsyncSessionLocal() as s:
        r = await s.execute(select(FAQ).order_by(FAQ.intent))
        faqs = r.scalars().all()
        print(f"Total FAQs: {len(faqs)}\n")
        for fq in faqs:
            print(f"  [{fq.language}] {fq.intent:20s} | {fq.question[:60]}")

asyncio.run(main())
