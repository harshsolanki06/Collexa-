from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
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
    version="3.0.0",
    docs_url=None,    # Disable default /docs
    redoc_url=None,   # Disable default /redoc
)


@app.get("/docs", include_in_schema=False)
async def custom_swagger_ui():
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title="College AI Agent – Swagger UI",
        swagger_js_url="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js",
        swagger_css_url="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css",
    )


@app.get("/redoc", include_in_schema=False)
async def custom_redoc():
    return get_redoc_html(
        openapi_url="/openapi.json",
        title="College AI Agent – ReDoc",
        redoc_js_url="https://unpkg.com/redoc@latest/bundles/redoc.standalone.js",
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


# ── COLLEXA Premium Voice UI ───────────────────────────────────────────────────
@app.get("/collexa")
async def collexa_ui():
    """Serve the premium COLLEXA AI voice assistant interface."""
    return FileResponse(
        "app/static/collexa.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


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
    """Initialize / update default FAQs in the database."""
    from app.db import AsyncSessionLocal
    from app.models import FAQ
    from sqlalchemy.future import select

    cn = settings.COLLEGE_NAME
    ph = settings.COLLEGE_PHONE
    oh = settings.OFFICE_HOURS

    default_faqs = [
        {
            "intent": "admission",
            "question": "How to get admission at ICEM?",
            "answer": (
                "Admissions at Indira College of Engineering and Management, ICEM Pune, are open for 2025-26! "
                "For First Year B.Tech programs, admission is through MHT-CET or JEE Main scores. "
                "For Direct Second Year lateral entry, you need a diploma in the relevant field. "
                "For MBA: graduation degree plus CAT, MAT, CMAT, or MHT-CET MBA score. "
                "For MCA: B.Sc, BCA, or B.Tech degree. "
                "Merit lists for 2025-26 are on indiraicem.ac.in. "
                "First Year admissions: Prof. Ashwin Dharme - 7720010705 or 7720010706. "
                "Missed call helpline: 1800 267 1999. Email: admissions@indiraicem.ac.in."
            ),
            "language": "en",
            "keywords": ["admission", "apply", "application", "enroll", "requirements", "eligibility"],
        },
        {
            "intent": "fees",
            "question": "What is the fee structure at ICEM?",
            "answer": (
                "At Indira College of Engineering and Management, ICEM Pune, fees vary by program. "
                "The 2026-27 FRA approved fees are on indiraicem.ac.in. "
                "B.Tech programs: approximately 1.2 to 1.5 lakh rupees per year. "
                "MBA: approximately 1.5 lakh per year. MCA: approximately 1.2 lakh per year. "
                "Scholarships available through MahaDBT for eligible students. "
                "For exact fees call 7720010705 or missed call 1800 267 1999."
            ),
            "language": "en",
            "keywords": ["fee", "fees", "tuition", "cost", "charges", "how much"],
        },
        {
            "intent": "timings",
            "question": "What are the college timings?",
            "answer": (
                "Indira College of Engineering and Management, ICEM Pune, is open Monday to Saturday. "
                "Main office and admissions: 9 AM to 5 PM. "
                "Academic classes: 8 AM to 5 PM on weekdays. "
                "Closed on Sundays and public holidays. "
                "For specific department timings call 02114 661500 or email info@indiraicem.ac.in."
            ),
            "language": "en",
            "keywords": ["time", "timings", "hours", "schedule", "open", "close"],
        },
        {
            "intent": "location",
            "question": "Where is ICEM located?",
            "answer": (
                "Indira College of Engineering and Management, ICEM, is at "
                "Survey Number 276, At Post Parandwadi, Near Somatne Phata, Tal Maval, "
                "Indira College Road, Pune, Maharashtra, PIN 410506. "
                "Also known as Indira Chanakya Campus. "
                "Search on Google Maps for directions. Phone: 02114 661500."
            ),
            "language": "en",
            "keywords": ["where", "location", "address", "campus", "directions"],
        },
        {
            "intent": "courses",
            "question": "What programs does ICEM offer?",
            "answer": (
                "Indira College of Engineering and Management, ICEM Pune, offers a wide range of programs. "
                "B.Tech 4-year programs: Computer Engineering, Mechanical Engineering, "
                "Artificial Intelligence and Data Science, Electronics and Telecommunication, "
                "Information Technology, and Civil Engineering. "
                "Postgraduate: MBA 2-year, MCA 2-year, M.Tech Mechanical, M.Tech Computer Science. "
                "Integrated: BCA plus MCA, BBA plus MBA. "
                "All programs are NAAC accredited, SPPU affiliated, and AICTE approved."
            ),
            "language": "en",
            "keywords": ["course", "courses", "program", "degree", "study"],
        },
        # ── PLACEMENTS ───────────────────────────────────────────────────────
        {
            "intent": "placements",
            "question": "What is the placement record at ICEM?",
            "answer": (
                "Indira College of Engineering and Management, ICEM Pune, has an excellent placement record. "
                "More than 350 companies recruit from our campus every year. "
                "Our placement services include Alumni Mentorship, Corporate Recruitment Drives, "
                "Internship programs, and Career Development Workshops covering communication, "
                "mock interviews, and personal branding. "
                "Notable alumni work at Microsoft, Vanderlande in Saudi Arabia, and ABN Amro Bank in Netherlands. "
                "For detailed placement statistics, visit indiraicem.ac.in slash placement or call 7720010705."
            ),
            "language": "en",
            "keywords": ["placement", "job", "internship", "company", "salary", "package"],
        },
        # ── FACILITIES ───────────────────────────────────────────────────────
        {
            "intent": "facilities",
            "question": "What facilities does ICEM have?",
            "answer": (
                "Indira College of Engineering and Management, ICEM Pune, offers world-class facilities. "
                "Labs include: Programming Labs 1 and 2, AI and Research Labs 1 and 2, Project Lab, "
                "Database Management System Lab, iOS Apple Lab, Robotics and Automation Lab, "
                "Mechatronics Lab, CAD and Modelling Lab, Electronics and Digital Labs, "
                "and Communication and IoT Labs. "
                "The campus also has a library, sports facilities, canteen, Wi-Fi, and medical facilities. "
                "A 360-degree virtual tour is available on indiraicem.ac.in."
            ),
            "language": "en",
            "keywords": ["facility", "facilities", "laboratory", "labs", "infrastructure"],
        },
        # ── HOSTEL ───────────────────────────────────────────────────────────
        {
            "intent": "hostel",
            "question": "Is there hostel facility at ICEM?",
            "answer": (
                "For hostel and accommodation details at Indira College of Engineering and Management, ICEM Pune, "
                "please contact the college directly. "
                "Call: 02114 661500 or give a missed call to 1800 267 1999 — our team will call you back. "
                "Email: info@indiraicem.ac.in for hostel availability, fees, and facilities."
            ),
            "language": "en",
            "keywords": ["hostel", "accommodation", "room", "stay", "mess", "boarding"],
        },
        # ── CONTACT ──────────────────────────────────────────────────────────
        {
            "intent": "contact",
            "question": "How to contact ICEM?",
            "answer": (
                "You can contact Indira College of Engineering and Management, ICEM, through multiple channels. "
                "Main office: 02114 661500. "
                "Admissions helpline: 1800 267 1999 (missed call — team will call back). "
                "First Year Engineering admissions: Prof. Ashwin Dharme at 7720010705 or 7720010706. "
                "Email: admissions@indiraicem.ac.in or info@indiraicem.ac.in. "
                "MCA: Darshana Desai at 8637701203. MBA: Archana Salve at 8637701202. "
                "Instagram: @icem_pune."
            ),
            "language": "en",
            "keywords": ["contact", "phone", "number", "email", "call", "reach"],
        },
        # ── SCHOLARSHIP ──────────────────────────────────────────────────────
        {
            "intent": "scholarship",
            "question": "Are there scholarships at ICEM?",
            "answer": (
                "Yes! Scholarships are available at Indira College of Engineering and Management, ICEM Pune. "
                "Government scholarships through MahaDBT are available for SC, ST, OBC, VJNT, and EBC category students. "
                "Merit-based scholarships may also be available for high-achieving students. "
                "For scholarship info: visit mahadbt.maharashtra.gov.in or call 02114 661500. "
                "Email: admissions@indiraicem.ac.in. Toll-free: 1800 267 1999."
            ),
            "language": "en",
            "keywords": ["scholarship", "financial aid", "waiver", "concession", "discount"],
        },
    ]

    async with AsyncSessionLocal() as session:
        for faq_data in default_faqs:
            query = select(FAQ).where(
                FAQ.intent == faq_data["intent"],
                FAQ.language == faq_data["language"],
            )
            result = await session.execute(query)
            existing = result.scalars().first()
            if existing:
                existing.answer   = faq_data["answer"]
                existing.question = faq_data["question"]
            else:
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
