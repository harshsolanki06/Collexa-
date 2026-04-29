import io
import asyncio
from typing import Dict, Optional
import logging
import httpx
from app.config import settings

logger = logging.getLogger(__name__)

try:
    from sarvamai import SarvamAI
    SARVAM_AVAILABLE = True
except ImportError:
    SARVAM_AVAILABLE = False


# ── Language code mapping ──────────────────────────────────────────────────────
SARVAM_SUPPORTED_LANGUAGES = {
    "en-IN", "hi-IN", "mr-IN", "bn-IN", "gu-IN",
    "kn-IN", "ml-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"
}

def normalize_language_code(code: str) -> str:
    """Map generic codes (e.g. en-US) to Sarvam-compatible ones."""
    mapping = {"en-US": "en-IN", "en-GB": "en-IN"}
    return mapping.get(code, code if code in SARVAM_SUPPORTED_LANGUAGES else "en-IN")


# ── Persistent HTTP client for audio downloads ────────────────────────────────
_stt_http_client: Optional[httpx.AsyncClient] = None

def _get_stt_http_client() -> httpx.AsyncClient:
    global _stt_http_client
    if _stt_http_client is None or _stt_http_client.is_closed:
        _stt_http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=5.0, read=15.0, write=5.0, pool=5.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            follow_redirects=True,
        )
    return _stt_http_client


async def close_stt_http_client():
    global _stt_http_client
    if _stt_http_client and not _stt_http_client.is_closed:
        await _stt_http_client.aclose()
        _stt_http_client = None


# ── Dedicated thread-pool executor for the blocking Sarvam SDK call ───────────
import concurrent.futures
_stt_executor = concurrent.futures.ThreadPoolExecutor(
    max_workers=4, thread_name_prefix="sarvam_stt"
)


# ── Primary STT Service (Sarvam AI) ───────────────────────────────────────────
class STTService:
    """Speech-to-Text via Sarvam AI Saaras v3 model."""

    def __init__(self):
        if SARVAM_AVAILABLE and settings.SARVAM_API_KEY:
            self.client = SarvamAI(api_subscription_key=settings.SARVAM_API_KEY)
            logger.info("Sarvam AI STT service initialized (saaras:v3) — dedicated thread pool")
        else:
            self.client = None
            logger.warning("Sarvam AI not available — falling back to MockSTTService")

    async def transcribe_audio_url(self, audio_url: str, language_code: str = "en-IN") -> Dict:
        """Download audio from URL then transcribe via Sarvam (concurrent where possible)."""
        try:
            client = _get_stt_http_client()
            response = await client.get(audio_url)
            response.raise_for_status()
            audio_bytes = response.content
            return await self.transcribe_bytes(audio_bytes, language_code)
        except httpx.TimeoutException as e:
            logger.error(f"Timeout downloading audio from {audio_url}: {e}")
            return {"transcript": "", "confidence": 0.0,
                    "language_detected": language_code, "error": "download_timeout"}
        except Exception as e:
            logger.error(f"Error downloading audio from {audio_url}: {e}")
            return {"transcript": "", "confidence": 0.0,
                    "language_detected": language_code, "error": str(e)}

    async def transcribe_bytes(self, audio_bytes: bytes, language_code: str = "en-IN") -> Dict:
        """Transcribe raw audio bytes using Sarvam Saaras v3.
        
        Uses the dedicated thread-pool executor to avoid blocking the event loop.
        """
        if not self.client:
            return await MockSTTService().transcribe_bytes(audio_bytes, language_code)

        lang = normalize_language_code(language_code)

        def _sync_transcribe():
            audio_file = io.BytesIO(audio_bytes)
            audio_file.name = "audio.wav"
            return self.client.speech_to_text.transcribe(
                file=audio_file,
                model="saaras:v3",
                mode="transcribe",
                language_code=lang,
            )

        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(_stt_executor, _sync_transcribe)
            transcript = response.transcript if hasattr(response, "transcript") else ""
            return {
                "transcript": transcript,
                "confidence": 0.95,
                "language_detected": lang,
                "words": [],
            }
        except Exception as e:
            logger.error(f"Sarvam STT transcription error: {e}")
            return {"transcript": "", "confidence": 0.0,
                    "language_detected": lang, "error": str(e)}

    def detect_language(self, text: str) -> str:
        devanagari = range(0x0900, 0x097F)
        if any(ord(c) in devanagari for c in text):
            return "hi-IN"
        return "en-IN"


# ── Mock STT (no API key / local dev) ─────────────────────────────────────────
class MockSTTService:
    async def transcribe_audio_url(self, audio_url: str, language_code: str = "en-IN") -> Dict:
        return await self.transcribe_bytes(b"", language_code)

    async def transcribe_bytes(self, audio_bytes: bytes, language_code: str = "en-IN") -> Dict:
        mock_responses = {
            "en-IN": "What are the admission requirements for computer science?",
            "hi-IN": "कंप्यूटर साइंस में प्रवेश की क्या आवश्यकताएं हैं?",
            "mr-IN": "संगणक शास्त्रात प्रवेशाची आवश्यकता काय आहेत?",
        }
        return {
            "transcript": mock_responses.get(language_code, mock_responses["en-IN"]),
            "confidence": 0.95,
            "language_detected": language_code,
            "words": [],
        }

    def detect_language(self, text: str) -> str:
        return "en-IN"


# ── Service factory ────────────────────────────────────────────────────────────
def get_stt_service():
    if SARVAM_AVAILABLE and settings.SARVAM_API_KEY:
        return STTService()
    logger.warning("Sarvam AI STT not available — using MockSTTService")
    return MockSTTService()


stt_service = get_stt_service()
