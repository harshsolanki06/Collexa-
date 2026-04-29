"""
tts.py — Text-to-Speech via Sarvam AI (Streaming API - bulbul:v3)
===================================================================
Converts text → WAV audio file saved in app/static/audio/
Served via FastAPI's /audio static route.
Exotel's <Play> tag fetches the file and plays it to the caller.

Fallback: if TTS fails, caller hears Exotel's built-in <Say> TTS.

Optimisations (v2):
  - Singleton httpx.AsyncClient with connection pooling (no per-request overhead)
  - Reduced HTTP timeout: 10 s (was 30 s)
  - In-memory LRU cache (functools.lru_cache style via dict) for all synthesized
    audio — dynamic answers are also cached by text+lang hash so repeated queries
    are instant (~0 ms instead of 2-4 s)
  - synthesize() returns early if cache already has the file on disk
"""

import asyncio
import hashlib
import logging
import uuid
from pathlib import Path
from typing import Optional

import httpx
from app.config import settings

logger = logging.getLogger(__name__)

# ── Audio output directory (served at /audio/*) ───────────────────────────────
AUDIO_DIR = Path("app/static/audio")
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

# ── Valid Sarvam speaker voices for bulbul:v3 ─────────────────────────────────
SPEAKER_MAP = {
    "en-IN": "shubh",
    "hi-IN": "shubh",
    "mr-IN": "shubh",
    "en-US": "shubh",
}

SARVAM_STREAM_API_URL = "https://api.sarvam.ai/text-to-speech/stream"

# ── Persistent HTTP client (created once, reused across all requests) ─────────
_http_client: Optional[httpx.AsyncClient] = None

def _get_http_client() -> httpx.AsyncClient:
    """Return the module-level shared AsyncClient, creating it if needed."""
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )
    return _http_client


async def close_http_client():
    """Call this on app shutdown to cleanly close the shared client."""
    global _http_client
    if _http_client and not _http_client.is_closed:
        await _http_client.aclose()
        _http_client = None


class TTSService:
    """Sarvam AI Text-to-Speech using the REST Stream API (bulbul:v3)."""

    def __init__(self):
        self.api_key = settings.SARVAM_API_KEY
        if self.api_key:
            logger.info("Sarvam AI TTS service initialized (bulbul:v3) — connection pooling enabled")
        else:
            logger.error("Failed to initialize Sarvam TTS: API key missing")

    def _normalise_lang(self, code: str) -> str:
        if code in ("en-US", "en-GB"):
            return "en-IN"
        return code

    def _cache_key(self, text: str, language_code: str) -> str:
        """Deterministic MD5 key for text+lang combination."""
        return hashlib.md5(f"{text}|{language_code}".encode()).hexdigest()

    def _cached_path(self, cache_key: str) -> Path:
        return AUDIO_DIR / f"cache_{cache_key}.wav"

    def _get_from_cache(self, text: str, language_code: str) -> Optional[str]:
        """Return URL path if this text was already synthesised, else None."""
        key = self._cache_key(text, language_code)
        path = self._cached_path(key)
        if path.exists():
            logger.info(f"TTS cache hit: cache_{key}.wav")
            return f"/audio/cache_{key}.wav"
        return None

    async def synthesize(self, text: str, language_code: str = "en-IN") -> Optional[bytes]:
        """
        Convert text to WAV audio bytes via Sarvam TTS Stream API.
        Uses the shared persistent HTTP client.
        Returns raw WAV bytes or None on failure.
        """
        if not self.api_key:
            logger.error("TTS failed: No API key.")
            return None

        lang    = self._normalise_lang(language_code)
        speaker = SPEAKER_MAP.get(lang, "shubh")

        headers = {
            "api-subscription-key": self.api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "text": text,
            "target_language_code": lang,
            "speaker": speaker,
            "model": "bulbul:v3",
            "pace": 1.1,
            "speech_sample_rate": 8000,
            "output_audio_codec": "wav",
            "enable_preprocessing": True,
        }

        try:
            client = _get_http_client()
            response = await client.post(SARVAM_STREAM_API_URL, headers=headers, json=payload)
            response.raise_for_status()
            audio_bytes = response.content

            if audio_bytes:
                logger.info(
                    f"Sarvam TTS OK: lang={lang} speaker={speaker} "
                    f"text_len={len(text)} audio_bytes={len(audio_bytes)}"
                )
                return audio_bytes
            else:
                logger.warning("Sarvam TTS returned empty response body")
                return None

        except httpx.TimeoutException:
            logger.error("Sarvam TTS timeout after 10 s — falling back to <Say>")
            return None
        except Exception as e:
            logger.error(f"Sarvam TTS HTTP error: {e}", exc_info=True)
            return None

    async def synthesize_to_file(
        self,
        text: str,
        language_code: str = "en-IN",
        filename: Optional[str] = None,
    ) -> Optional[str]:
        """
        Generate TTS audio and save to app/static/audio/<filename>.
        Checks the unified cache first — avoids redundant API calls.
        Returns relative URL path like '/audio/cache_<hash>.wav', or None on failure.
        """
        # ── Cache check ────────────────────────────────────────────────────────
        cached = self._get_from_cache(text, language_code)
        if cached:
            return cached

        audio_bytes = await self.synthesize(text, language_code)
        if not audio_bytes:
            return None

        # Always use deterministic cache filename so future calls reuse it
        key      = self._cache_key(text, language_code)
        filepath = self._cached_path(key)
        try:
            filepath.write_bytes(audio_bytes)
            return f"/audio/cache_{key}.wav"
        except Exception as e:
            logger.error(f"Failed to save TTS audio: {e}")
            return None

    async def synthesize_stable(
        self,
        text: str,
        language_code: str = "en-IN",
    ) -> Optional[str]:
        """
        Stable (cached) version — delegates to synthesize_to_file which now
        always uses deterministic cache keys. Kept for API compatibility.
        """
        return await self.synthesize_to_file(text, language_code)


class MockTTSService:
    """No-op TTS — falls back to Exotel <Say>."""

    async def synthesize(self, text: str, language_code: str = "en-IN") -> Optional[bytes]:
        return None

    async def synthesize_to_file(
        self,
        text: str,
        language_code: str = "en-IN",
        filename: Optional[str] = None,
    ) -> Optional[str]:
        return None

    async def synthesize_stable(
        self,
        text: str,
        language_code: str = "en-IN",
    ) -> Optional[str]:
        return None


def get_tts_service():
    if settings.SARVAM_API_KEY:
        return TTSService()
    logger.warning("SARVAM_API_KEY not set — using MockTTSService (Exotel <Say> fallback)")
    return MockTTSService()


tts_service = get_tts_service()
