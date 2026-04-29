"""
retell_service.py — Retell AI integration service

Handles:
  - Webhook signature verification
  - Outbound call creation via Retell REST API
  - Agent creation/update helper
  - Goodbye detection (shared utility)
"""

import hashlib
import hmac
import logging
from typing import Dict, Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

RETELL_BASE_URL = "https://api.retellai.com"


class RetellService:
    """Handles Retell AI REST API calls and webhook verification."""

    # ------------------------------------------------------------------ #
    #  Signature validation                                                #
    # ------------------------------------------------------------------ #

    def verify_webhook(self, raw_body: bytes, signature: Optional[str]) -> bool:
        """
        Verify Retell AI webhook signature.
        Retell signs the raw body with HMAC-SHA256 using your API key.
        Header: x-retell-signature
        """
        if not settings.RETELL_API_KEY:
            logger.warning("RETELL_API_KEY not set — skipping signature check")
            return True

        if not signature:
            logger.warning("Missing x-retell-signature header")
            return False

        try:
            expected = hmac.new(
                settings.RETELL_API_KEY.encode("utf-8"),
                raw_body,
                hashlib.sha256,
            ).hexdigest()
            return hmac.compare_digest(expected, signature)
        except Exception as e:
            logger.error(f"Webhook signature verification error: {e}")
            return False

    # ------------------------------------------------------------------ #
    #  Agent management                                                    #
    # ------------------------------------------------------------------ #

    async def create_agent(
        self,
        llm_websocket_url: str,
        agent_name: str = "College AI Agent",
        language: str = "en-IN",
    ) -> Optional[Dict]:
        """
        Create a Retell AI Agent via REST API pointing to our WebSocket.
        Returns the created agent dict (includes agent_id).
        """
        payload = {
            "response_engine": {
                "type": "custom-llm",
                "llm_websocket_url": llm_websocket_url,
            },
            "voice_id": "11labs-Adrian",       # Natural English voice
            "agent_name": agent_name,
            "language": language,
            "webhook_url": f"{settings.BASE_URL}/retell-webhook",
            "webhook_events": ["call_started", "call_ended", "call_analyzed"],
            "enable_backchannel": True,
            "responsiveness": 1.0,
            "interruption_sensitivity": 0.8,
            "end_call_after_silence_ms": 15000,
            "normalize_for_speech": True,
        }

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    f"{RETELL_BASE_URL}/create-agent",
                    headers={
                        "Authorization": f"Bearer {settings.RETELL_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                if resp.status_code == 201:
                    data = resp.json()
                    logger.info(f"Retell agent created: {data.get('agent_id')}")
                    return data
                else:
                    logger.error(f"Failed to create Retell agent: {resp.status_code} {resp.text}")
        except Exception as e:
            logger.error(f"Error creating Retell agent: {e}")

        return None

    async def get_agent(self, agent_id: str) -> Optional[Dict]:
        """Fetch agent details from Retell API."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{RETELL_BASE_URL}/get-agent/{agent_id}",
                    headers={"Authorization": f"Bearer {settings.RETELL_API_KEY}"},
                )
                if resp.status_code == 200:
                    return resp.json()
        except Exception as e:
            logger.error(f"Error fetching Retell agent: {e}")
        return None

    async def update_agent(self, agent_id: str, updates: Dict) -> Optional[Dict]:
        """Update an existing Retell agent."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.patch(
                    f"{RETELL_BASE_URL}/update-agent/{agent_id}",
                    headers={
                        "Authorization": f"Bearer {settings.RETELL_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json=updates,
                )
                if resp.status_code == 200:
                    return resp.json()
                logger.error(f"Update agent failed: {resp.status_code} {resp.text}")
        except Exception as e:
            logger.error(f"Error updating Retell agent: {e}")
        return None

    # ------------------------------------------------------------------ #
    #  Outbound calls                                                      #
    # ------------------------------------------------------------------ #

    async def create_phone_call(
        self,
        from_number: str,
        to_number: str,
        agent_id: Optional[str] = None,
    ) -> Optional[Dict]:
        """
        Initiate an outbound phone call via Retell AI.
        Requires a Retell phone number configured on the dashboard.
        """
        _agent_id = agent_id or settings.RETELL_AGENT_ID
        if not _agent_id:
            logger.error("No RETELL_AGENT_ID configured for outbound call")
            return None

        payload = {
            "from_number": from_number,
            "to_number": to_number,
            "override_agent_id": _agent_id,
        }

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    f"{RETELL_BASE_URL}/v2/create-phone-call",
                    headers={
                        "Authorization": f"Bearer {settings.RETELL_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                if resp.status_code == 201:
                    return resp.json()
                logger.error(f"Create phone call failed: {resp.status_code} {resp.text}")
        except Exception as e:
            logger.error(f"Error creating Retell phone call: {e}")
        return None

    async def get_call(self, call_id: str) -> Optional[Dict]:
        """Fetch call details from Retell API."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{RETELL_BASE_URL}/v2/get-call/{call_id}",
                    headers={"Authorization": f"Bearer {settings.RETELL_API_KEY}"},
                )
                if resp.status_code == 200:
                    return resp.json()
        except Exception as e:
            logger.error(f"Error fetching Retell call: {e}")
        return None

    # ------------------------------------------------------------------ #
    #  Utility helpers                                                     #
    # ------------------------------------------------------------------ #

    def detect_goodbye(self, text: str) -> bool:
        """Detect if the caller wants to end the call."""
        goodbye_patterns = [
            "goodbye", "bye", "thank you", "thanks", "that's all",
            "no more questions", "end call", "stop", "no thank you",
            "i'm done", "that is all", "nothing else",
            "अलविदा", "बाय", "धन्यवाद", "शुक्रिया", "बस", "और कुछ नहीं",
            "बस एवढेच", "आणखी काही नाही",
        ]
        text_lower = text.lower()
        return any(p in text_lower for p in goodbye_patterns)

    def detect_transfer_request(self, text: str) -> bool:
        """Detect if caller wants to talk to a human."""
        transfer_patterns = [
            "human", "person", "staff", "agent", "representative",
            "real person", "connect me", "talk to someone", "transfer",
            "मानव", "व्यक्ति", "कर्मचारी", "जोड़ें",
        ]
        text_lower = text.lower()
        return any(p in text_lower for p in transfer_patterns)


# Module-level singleton
retell_service = RetellService()
