import os
from pathlib import Path
from dotenv import load_dotenv

# Load from app/.env first (project-specific), then fall back to root .env
_base = Path(__file__).resolve().parent
load_dotenv(_base / ".env")          # app/.env
load_dotenv(_base.parent / ".env")   # root .env (fallback)

class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./college_ai.db")

    # ── Retell AI Configuration ─────────────────────────────────────────
    RETELL_API_KEY: str = os.getenv("RETELL_API_KEY", "")
    RETELL_AGENT_ID: str = os.getenv("RETELL_AGENT_ID", "")

    # ── Sarvam AI Configuration (kept for /simulate-call) ──────────────
    SARVAM_API_KEY: str = os.getenv("SARVAM_API_KEY", "")

    # ── Application Settings ────────────────────────────────────────────
    BASE_URL: str = os.getenv("BASE_URL", "http://localhost:8000")
    DEBUG: bool = os.getenv("DEBUG", "True").lower() == "true"
    ADMIN_API_KEY: str = os.getenv("ADMIN_API_KEY", "")

    # ── College Information ─────────────────────────────────────────────
    COLLEGE_NAME: str = os.getenv("COLLEGE_NAME", "ABC College")
    COLLEGE_PHONE: str = os.getenv("COLLEGE_PHONE", "+1234567890")
    OFFICE_HOURS: str = os.getenv("OFFICE_HOURS", "9 AM to 5 PM, Monday to Saturday")

    # ── Language Settings ───────────────────────────────────────────────
    DEFAULT_LANGUAGE: str = os.getenv("DEFAULT_LANGUAGE", "en-IN")
    SUPPORTED_LANGUAGES: list = ["en-IN", "hi-IN", "mr-IN"]


settings = Settings()
