from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import logging
from pathlib import Path
from app.routers import simulate, faqs, call_logs, voice
from app.db import init_models, migrate_faq_uniqueness
from app.config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="College AI Agent Backend",
    description="AI-powered voice calling agent for college inquiries (Retell AI)",
    version="3.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict to specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static files
STATIC_DIR = Path("app/static")
STATIC_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DIR = STATIC_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/audio", StaticFiles(directory=str(AUDIO_DIR)), name="audio")

# Include routers
app.include_router(voice.router,     prefix="",          tags=["Voice"])
app.include_router(simulate.router,  prefix="",          tags=["Simulation"])
app.include_router(faqs.router,      prefix="/faqs",     tags=["FAQs"])
app.include_router(call_logs.router, prefix="/call-logs", tags=["Call Logs"])


# ── Desktop test page ─────────────────────────────────────────────────────────
@app.get("/test-call")
async def test_call_page():
    """Serve the browser-based voice test page."""
    return FileResponse("app/static/test_call.html")


@app.on_event("startup")
async def startup():
    logger.info("Starting College AI Voice Agent (Retell AI + Keyword NLU)...")
    await init_models()
    await migrate_faq_uniqueness()
    logger.info("Database initialized")
    await init_default_faqs()
    logger.info("Default FAQs initialized")

    if settings.RETELL_API_KEY:
        logger.info(f"✅ Retell AI configured — API key present")
        logger.info(
            f"📡 WebSocket endpoint: "
            f"{settings.BASE_URL.replace('https://','wss://').replace('http://','ws://')}"
            f"/llm-websocket/{{call_id}}"
        )
        if settings.RETELL_AGENT_ID:
            logger.info(f"🤖 Retell Agent ID: {settings.RETELL_AGENT_ID}")
        else:
            logger.warning(
                "⚠️  RETELL_AGENT_ID not set. "
                "POST /retell-setup to create an agent automatically."
            )
    else:
        logger.warning("⚠️  RETELL_API_KEY not configured!")

    logger.info("🚀 Agent ready!")


@app.on_event("shutdown")
async def shutdown():
    logger.info("Shutting down...")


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
                f"{settings.COLLEGE_NAME} campus is located at our main campus address. "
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
    llm_ws = (
        settings.BASE_URL
        .replace("https://", "wss://")
        .replace("http://", "ws://")
        + "/llm-websocket/{call_id}"
    )
    return {
        "status": "Backend running",
        "message": f"{settings.COLLEGE_NAME} AI Agent API",
        "version": "3.0.0",
        "telephony": "Retell AI",
        "services": {
            "voice_test":  "/voice/test",
            "faqs":        "/faqs/",
            "call_logs":   "/call-logs/",
            "simulate":    "/simulate-call",
            "setup_agent": "POST /retell-setup",
            "webhook":     "/retell-webhook",
        },
        "retell": {
            "configured": bool(settings.RETELL_API_KEY),
            "agent_id":   settings.RETELL_AGENT_ID or "Not configured",
            "llm_websocket_url": llm_ws,
        },
        "college": {
            "name":         settings.COLLEGE_NAME,
            "phone":        settings.COLLEGE_PHONE,
            "office_hours": settings.OFFICE_HOURS,
        },
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "services": {
            "database": "connected",
            "retell":   "configured" if settings.RETELL_API_KEY else "not configured",
            "agent_id": settings.RETELL_AGENT_ID or "not set",
        },
        "mode": "Retell AI (Built-in STT + TTS + Custom LLM WebSocket)",
    }
