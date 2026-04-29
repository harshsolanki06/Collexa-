from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import logging
from pathlib import Path
from app.routers import simulate, faqs, call_logs, voice
from app.routers.voice import pre_generate_static_audio
from app.db import init_models, migrate_faq_uniqueness
from app.config import settings
from app.services.tts import close_http_client as close_tts_client
from app.services.stt import close_stt_http_client

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="College AI Agent Backend",
    description="AI-powered voice calling agent for college inquiries (Exotel)",
    version="2.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict to specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve Sarvam TTS audio files — must be mounted BEFORE routers
AUDIO_DIR = Path("app/static/audio")
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/audio", StaticFiles(directory=str(AUDIO_DIR)), name="audio")

# Include routers
app.include_router(voice.router, prefix="", tags=["Voice"])
app.include_router(simulate.router, prefix="", tags=["Simulation"])
app.include_router(faqs.router, prefix="/faqs", tags=["FAQs"])
app.include_router(call_logs.router, prefix="/call-logs", tags=["Call Logs"])


@app.on_event("startup")
async def startup():
    logger.info("Starting College AI Voice Agent (Sarvam STT + TTS + Keyword NLU)...")
    await init_models()
    await migrate_faq_uniqueness()
    logger.info("Database initialized")
    await init_default_faqs()
    logger.info("Default FAQs initialized")
    logger.info("Pre-generating greeting/goodbye audio via Sarvam TTS...")
    await pre_generate_static_audio()
    logger.info("Static audio pre-generated — agent ready!")


@app.on_event("shutdown")
async def shutdown():
    logger.info("Shutting down — closing shared HTTP clients...")
    await close_tts_client()
    await close_stt_http_client()
    logger.info("HTTP clients closed.")


async def init_default_faqs():
    """Initialize default FAQs in the database if none exist."""
    from app.db import AsyncSessionLocal
    from app.models import FAQ
    from sqlalchemy.future import select

    default_faqs = [
        {
            "intent": "admission",
            "question": "What are the admission requirements?",
            "answer": (
                f"For admissions to {settings.COLLEGE_NAME}, please visit our admissions office "
                f"during {settings.OFFICE_HOURS}. You can also call us at {settings.COLLEGE_PHONE} "
                f"for detailed information about specific courses and requirements."
            ),
            "language": "en",
            "keywords": ["admission", "apply", "application", "enroll", "requirements"],
        },
        {
            "intent": "fees",
            "question": "What are the course fees?",
            "answer": (
                f"Course fees vary by program. Please contact our fees office at "
                f"{settings.COLLEGE_PHONE} or visit during {settings.OFFICE_HOURS} "
                f"for the detailed fee structure of specific courses."
            ),
            "language": "en",
            "keywords": ["fee", "fees", "tuition", "cost", "charges"],
        },
        {
            "intent": "timings",
            "question": "What are the office hours?",
            "answer": (
                f"Our office hours are {settings.OFFICE_HOURS}. You can visit us during these "
                f"hours or call {settings.COLLEGE_PHONE} for any inquiries."
            ),
            "language": "en",
            "keywords": ["time", "timings", "hours", "schedule", "open", "close"],
        },
        {
            "intent": "location",
            "question": "Where is the college located?",
            "answer": (
                f"{settings.COLLEGE_NAME} campus is located at [College Address]. "
                f"For directions, please call us at {settings.COLLEGE_PHONE}."
            ),
            "language": "en",
            "keywords": ["where", "location", "address", "campus", "directions"],
        },
        {
            "intent": "courses",
            "question": "What courses do you offer?",
            "answer": (
                f"{settings.COLLEGE_NAME} offers various undergraduate and postgraduate programs. "
                f"For detailed course information, please visit our office during "
                f"{settings.OFFICE_HOURS} or call {settings.COLLEGE_PHONE}."
            ),
            "language": "en",
            "keywords": ["course", "courses", "program", "degree", "study"],
        },
    ]

    async with AsyncSessionLocal() as session:
        for faq_data in default_faqs:
            query = select(FAQ).where(
                FAQ.intent == faq_data["intent"],
                FAQ.language == faq_data["language"],
            )
            result = await session.execute(query)
            if not result.scalars().first():
                session.add(FAQ(**faq_data))
        await session.commit()


@app.get("/")
async def root():
    return {
        "status": "Backend running",
        "message": f"{settings.COLLEGE_NAME} AI Agent API",
        "version": "2.0.0",
        "telephony": "Exotel",
        "services": {
            "voice": "/voice/test",
            "faqs": "/faqs/",
            "call_logs": "/call-logs/",
            "simulate": "/simulate-call",
        },
        "college": {
            "name": settings.COLLEGE_NAME,
            "phone": settings.COLLEGE_PHONE,
            "office_hours": settings.OFFICE_HOURS,
        },
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "services": {
            "database": "connected",
            "exotel":   "configured" if settings.EXOTEL_ACCOUNT_SID else "not configured",
            "sarvam":   "configured" if settings.SARVAM_API_KEY    else "not configured",
        },
        "mode": "Free Speech (Sarvam STT + Keyword NLU + Sarvam TTS)",
    }
