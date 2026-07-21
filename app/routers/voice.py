"""
voice.py — AI Voice Agent powered by Retell AI (Custom LLM WebSocket)
======================================================================

How it works:
  1. Caller dials the phone number linked to the Retell AI agent
  2. Retell AI handles all audio (STT + TTS) and connects to our WebSocket:
       wss://BASE_URL/llm-websocket/{call_id}
  3. Our server receives the live transcript and runs NLU / FAQ lookup
  4. We send back the text response — Retell speaks it to the caller
  5. Retell fires HTTP webhooks (call_started, call_ended) → /retell-webhook

WebSocket Protocol (Retell → Server):
  - "call_details"      : first message with call metadata → send greeting
  - "ping_pong"         : keep-alive → echo back timestamp
  - "update_only"       : live transcript update (no response needed)
  - "response_required" : user finished speaking → send FAQ answer
  - "reminder_required" : silence too long → send prompt

WebSocket Protocol (Server → Retell):
  - { response_type: "config", ... }       : setup on connect
  - { response_type: "ping_pong", ... }    : heartbeat reply
  - { response_type: "response", ... }     : agent speech text
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Header, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.config import settings
from app.db import AsyncSessionLocal
from app.models import CallLog
from app.services.nlu import nlu_service
from app.services.retell_service import retell_service

router = APIRouter()
logger = logging.getLogger(__name__)


# ── Response text per language ─────────────────────────────────────────────────

GREETING = {
    "en-IN": (
        "Hello! Welcome to {college}. I am your AI assistant. "
        "How can I help you today? You can ask me about admissions, fees, "
        "office hours, location, or courses."
    ),
    "hi-IN": (
        "नमस्ते! {college} में आपका स्वागत है। मैं आपका AI सहायक हूँ। "
        "आज मैं आपकी कैसे मदद कर सकता हूँ?"
    ),
    "mr-IN": (
        "नमस्कार! {college} मध्ये आपले स्वागत आहे। मी आपला AI सहाय्यक आहे। "
        "आज मी आपली कशी मदत करू शकतो?"
    ),
}

FOLLOWUP = {
    "en-IN": "Is there anything else I can help you with?",
    "hi-IN": "क्या मैं आपकी और कोई मदद कर सकता हूँ?",
    "mr-IN": "मी तुमची आणखी काही मदत करू शकतो का?",
}

GOODBYE = {
    "en-IN": "Thank you for calling {college}. Have a great day! Goodbye!",
    "hi-IN": "कॉल करने के लिए धन्यवाद! आपका दिन शुभ हो! अलविदा!",
    "mr-IN": "कॉल केल्याबद्दल धन्यवाद! आपला दिवस चांगला जावो! अलविदा!",
}

NO_INPUT = {
    "en-IN": "I didn't quite catch that. Could you please repeat your question?",
    "hi-IN": "मुझे आपकी बात समझ नहीं आई। कृपया दोबारा बोलें।",
    "mr-IN": "मला तुमचे नीट ऐकू आले नाही. कृपया पुन्हा सांगा.",
}

TRANSFER_MSG = {
    "en-IN": "Let me connect you with our staff. Please hold on.",
    "hi-IN": "मैं आपको हमारे कर्मचारी से जोड़ रहा हूँ। कृपया रुकें।",
    "mr-IN": "मी तुम्हाला आमच्या कर्मचाऱ्यांशी जोडतो. थांबा.",
}

UNKNOWN_ANSWER = {
    "en-IN": (
        "I'm sorry, I don't have specific information about that right now. "
        "For detailed information, please visit our office during {hours} "
        "or call us at {phone}. Is there anything else I can help you with?"
    ),
    "hi-IN": (
        "मुझे खेद है, इस समय मेरे पास उस विषय की विशेष जानकारी नहीं है। "
        "कृपया {hours} के दौरान हमारे कार्यालय में आएं या {phone} पर कॉल करें।"
    ),
    "mr-IN": (
        "माफ करा, सध्या माझ्याकडे त्याबद्दल विशेष माहिती नाही. "
        "कृपया {hours} दरम्यान आमच्या कार्यालयात भेट द्या किंवा {phone} वर संपर्क करा."
    ),
}


# ── Helpers ────────────────────────────────────────────────────────────────────

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def _lang(code: str) -> str:
    """Normalise language code."""
    if code in ("en-IN", "en-US", "en-GB", "en"):
        return "en-IN"
    if code.startswith("hi"):
        return "hi-IN"
    if code.startswith("mr"):
        return "mr-IN"
    return "en-IN"


def _extract_last_user_utterance(transcript: list) -> str:
    """Get the most recent user message from the transcript array."""
    for entry in reversed(transcript):
        if entry.get("role") == "user":
            return entry.get("content", "").strip()
    return ""


def _build_response(
    response_id: int,
    content: str,
    end_call: bool = False,
    transfer_number: Optional[str] = None,
) -> str:
    """Build a Retell response JSON string."""
    payload: dict = {
        "response_type": "response",
        "response_id": response_id,
        "content": content,
        "content_complete": True,
        "end_call": end_call,
    }
    if transfer_number:
        payload["transfer_number"] = transfer_number
    return json.dumps(payload)


# ── Chat request model ────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str
    language: str = "en-US"


# ── Text chat endpoint: POST /chat ────────────────────────────────────────────

@router.post("/chat")
async def text_chat(req: ChatRequest):
    """
    Text-based chat endpoint.
    Accepts a user message, runs NLU intent detection,
    and returns the AI response. Works without a voice call.
    """
    lang = _lang(req.language or "en-US")
    college = settings.COLLEGE_NAME
    hours = settings.OFFICE_HOURS
    phone = settings.COLLEGE_PHONE

    user_text = req.message.strip()
    if not user_text:
        return {"reply": "Please type a question and I'll help you!", "intent": "empty", "confidence": 0.0}

    # Run NLU
    nlu_result = await nlu_service.predict_intent(user_text, lang)
    intent = nlu_result.get("intent", "unknown")
    ai_answer = nlu_result.get("answer", "")
    confidence = nlu_result.get("confidence", 0.0)

    # Build response text
    if ai_answer:
        followup = FOLLOWUP.get(lang, FOLLOWUP["en-IN"])
        reply = f"{ai_answer} {followup}"
    else:
        reply = UNKNOWN_ANSWER.get(lang, UNKNOWN_ANSWER["en-IN"]).format(
            hours=hours, phone=phone
        )

    return {
        "reply": reply,
        "intent": intent,
        "confidence": confidence,
    }


# ── WebSocket endpoint: /llm-websocket/{call_id} ──────────────────────────────

@router.websocket("/llm-websocket/{call_id}")
async def llm_websocket(websocket: WebSocket, call_id: str):
    """
    Retell AI Custom LLM WebSocket endpoint.
    Retell connects here at the start of every call.
    """
    await websocket.accept()
    logger.info(f"[WS] Connected — call_id={call_id}")

    lang = _lang(settings.DEFAULT_LANGUAGE or "en-IN")
    college = settings.COLLEGE_NAME
    hours = settings.OFFICE_HOURS
    phone = settings.COLLEGE_PHONE
    call_sid = call_id        # Retell call_id acts as our call_sid
    response_id_counter = 0   # tracks latest response_id to avoid stale replies

    # Send config immediately on connect
    config_msg = json.dumps({
        "response_type": "config",
        "config": {
            "auto_reconnect": True,
            "call_details": True,
        }
    })
    await websocket.send_text(config_msg)

    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            interaction_type = data.get("interaction_type", "")

            # ── Ping-pong keep-alive ──────────────────────────────────────────
            if interaction_type == "ping_pong":
                pong = json.dumps({
                    "response_type": "ping_pong",
                    "timestamp": data.get("timestamp", 0),
                })
                await websocket.send_text(pong)
                continue

            # ── Call details (first real event) ──────────────────────────────
            if interaction_type == "call_details":
                call_info = data.get("call", {})
                from_number = call_info.get("from_number", "")
                to_number   = call_info.get("to_number", "")

                logger.info(
                    f"[WS] call_details — from={from_number} to={to_number}"
                )

                # Persist call log
                async with AsyncSessionLocal() as db:
                    result = await db.execute(
                        select(CallLog).where(CallLog.call_sid == call_sid)
                    )
                    if not result.scalars().first():
                        db.add(CallLog(
                            call_sid=call_sid,
                            from_number=from_number,
                            to_number=to_number,
                            call_status="in-progress",
                            started_at=datetime.utcnow(),
                        ))
                        await db.commit()

                # Send greeting
                response_id_counter += 1
                greeting_text = GREETING.get(lang, GREETING["en-IN"]).format(
                    college=college
                )
                await websocket.send_text(
                    _build_response(response_id_counter, greeting_text)
                )
                logger.info(f"[WS] Greeting sent for call={call_sid}")
                continue

            # ── Update only (live transcript, no response needed) ─────────────
            if interaction_type == "update_only":
                continue

            # ── Response / Reminder required ──────────────────────────────────
            if interaction_type in ("response_required", "reminder_required"):
                req_response_id = data.get("response_id", 0)

                # Skip if this is an outdated request
                if req_response_id < response_id_counter:
                    logger.debug(
                        f"[WS] Skipping stale response_id={req_response_id} "
                        f"(current={response_id_counter})"
                    )
                    continue

                response_id_counter = req_response_id
                transcript = data.get("transcript", [])
                user_text = _extract_last_user_utterance(transcript)

                logger.info(
                    f"[WS] {interaction_type} — "
                    f"response_id={req_response_id} text={user_text!r}"
                )

                # ── Silence / reminder ────────────────────────────────────────
                if interaction_type == "reminder_required" or not user_text:
                    no_input_text = NO_INPUT.get(lang, NO_INPUT["en-IN"])
                    await websocket.send_text(
                        _build_response(req_response_id, no_input_text)
                    )
                    continue

                t0 = time.monotonic()

                # ── Goodbye detection ─────────────────────────────────────────
                if retell_service.detect_goodbye(user_text):
                    logger.info(f"[WS] Goodbye detected for call={call_sid}")
                    bye_text = GOODBYE.get(lang, GOODBYE["en-IN"]).format(
                        college=college
                    )
                    await websocket.send_text(
                        _build_response(req_response_id, bye_text, end_call=True)
                    )
                    # Update call log
                    async with AsyncSessionLocal() as db:
                        result = await db.execute(
                            select(CallLog).where(CallLog.call_sid == call_sid)
                        )
                        log = result.scalars().first()
                        if log:
                            log.call_status = "completed"
                            log.ended_at = datetime.utcnow()
                            await db.commit()
                    continue

                # ── Transfer request detection ────────────────────────────────
                if retell_service.detect_transfer_request(user_text):
                    logger.info(f"[WS] Transfer request for call={call_sid}")
                    transfer_text = TRANSFER_MSG.get(lang, TRANSFER_MSG["en-IN"])
                    await websocket.send_text(
                        _build_response(
                            req_response_id,
                            transfer_text,
                            transfer_number=phone,
                        )
                    )
                    # Update call log
                    async with AsyncSessionLocal() as db:
                        result = await db.execute(
                            select(CallLog).where(CallLog.call_sid == call_sid)
                        )
                        log = result.scalars().first()
                        if log:
                            log.was_transferred = True
                            log.transfer_reason = "Caller requested human agent"
                            log.transferred_to = phone
                            await db.commit()
                    continue

                # ── NLU: Intent detection + FAQ answer ───────────────────────
                logger.info(f"[WS] Running NLU for: {user_text!r}")
                nlu_result = await nlu_service.predict_intent(user_text, lang)
                intent    = nlu_result.get("intent", "unknown")
                ai_answer = nlu_result.get("answer", "")
                transfer  = nlu_result.get("should_transfer", False)

                logger.info(
                    f"[WS] NLU done in {(time.monotonic()-t0)*1000:.0f}ms "
                    f"intent={intent} transfer={transfer}"
                )

                # ── NLU says transfer ─────────────────────────────────────────
                if transfer:
                    transfer_text = TRANSFER_MSG.get(lang, TRANSFER_MSG["en-IN"])
                    await websocket.send_text(
                        _build_response(
                            req_response_id,
                            transfer_text,
                            transfer_number=phone,
                        )
                    )
                    async with AsyncSessionLocal() as db:
                        result = await db.execute(
                            select(CallLog).where(CallLog.call_sid == call_sid)
                        )
                        log = result.scalars().first()
                        if log:
                            log.was_transferred = True
                            log.transfer_reason = nlu_result.get(
                                "transfer_reason", "Complex query"
                            )
                            log.transferred_to = phone
                            await db.commit()
                    continue

                # ── Build final response text ─────────────────────────────────
                if ai_answer:
                    followup = FOLLOWUP.get(lang, FOLLOWUP["en-IN"])
                    response_text = f"{ai_answer} {followup}"
                else:
                    response_text = UNKNOWN_ANSWER.get(
                        lang, UNKNOWN_ANSWER["en-IN"]
                    ).format(hours=hours, phone=phone)

                # Update call log with transcript and intent
                async with AsyncSessionLocal() as db:
                    result = await db.execute(
                        select(CallLog).where(CallLog.call_sid == call_sid)
                    )
                    log = result.scalars().first()
                    if log:
                        log.transcript = user_text
                        log.matched_intent = intent
                        log.matched_answer = ai_answer
                        log.language_detected = lang
                        await db.commit()

                await websocket.send_text(
                    _build_response(req_response_id, response_text)
                )
                logger.info(
                    f"[WS] Response sent in {(time.monotonic()-t0)*1000:.0f}ms "
                    f"for call={call_sid}"
                )
                continue

            # ── Unknown event type ────────────────────────────────────────────
            logger.debug(f"[WS] Unhandled interaction_type={interaction_type!r}")

    except WebSocketDisconnect:
        logger.info(f"[WS] Disconnected — call_id={call_id}")
    except Exception as e:
        logger.error(f"[WS] Error in call={call_id}: {e}", exc_info=True)
        try:
            await websocket.close()
        except Exception:
            pass


# ── Retell Webhook: POST /retell-webhook ──────────────────────────────────────

@router.post("/retell-webhook")
async def retell_webhook(
    request: Request,
    x_retell_signature: Optional[str] = Header(None, alias="x-retell-signature"),
):
    """
    Receives call lifecycle events from Retell AI:
      - call_started   : new call begins
      - call_ended     : call has ended
      - call_analyzed  : post-call analysis (sentiment, summary, etc.)
    """
    raw_body = await request.body()

    # Verify signature (skip in debug mode for easy local testing)
    if not settings.DEBUG:
        if not retell_service.verify_webhook(raw_body, x_retell_signature):
            logger.warning("[WEBHOOK] Invalid Retell signature — rejecting")
            return JSONResponse({"error": "Invalid signature"}, status_code=401)

    try:
        payload = json.loads(raw_body)
        event   = payload.get("event", "")
        call    = payload.get("call", {})
        call_id = call.get("call_id", "")

        logger.info(f"[WEBHOOK] event={event} call_id={call_id}")

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(CallLog).where(CallLog.call_sid == call_id)
            )
            log = result.scalars().first()

            if event == "call_started":
                if not log:
                    db.add(CallLog(
                        call_sid=call_id,
                        from_number=call.get("from_number", ""),
                        to_number=call.get("to_number", ""),
                        call_status="in-progress",
                        started_at=datetime.utcnow(),
                    ))
                    await db.commit()

            elif event == "call_ended":
                duration_ms = call.get("duration_ms", 0)
                duration_s  = duration_ms // 1000 if duration_ms else 0

                # Extract transcript summary if available
                transcript_obj = call.get("transcript_object", [])
                full_transcript = " | ".join(
                    f"{t.get('role','?')}: {t.get('content','')}"
                    for t in transcript_obj
                )

                if log:
                    log.call_status  = call.get("end_reason", "completed")
                    log.call_duration = duration_s
                    log.ended_at     = datetime.utcnow()
                    if full_transcript and not log.transcript:
                        log.transcript = full_transcript[:2000]
                    await db.commit()

            elif event == "call_analyzed":
                analysis = call.get("call_analysis", {})
                logger.info(
                    f"[WEBHOOK] Call analysis for {call_id}: "
                    f"sentiment={analysis.get('user_sentiment')} "
                    f"success={analysis.get('call_successful')}"
                )

        return JSONResponse({"status": "ok"})

    except Exception as e:
        logger.error(f"[WEBHOOK] Error: {e}", exc_info=True)
        return JSONResponse({"status": "error", "message": str(e)}, status_code=500)


# ── Health check ──────────────────────────────────────────────────────────────

@router.get("/voice/test")
async def test_voice_endpoint():
    """Health check — verify Retell AI configuration."""
    llm_ws_url = f"{settings.BASE_URL.replace('https://', 'wss://').replace('http://', 'ws://')}/llm-websocket"
    return {
        "status": "AI Voice Agent running (Retell AI)",
        "mode": "Custom LLM WebSocket (Retell AI STT + TTS + NLU)",
        "base_url": settings.BASE_URL,
        "college_name": settings.COLLEGE_NAME,
        "college_phone": settings.COLLEGE_PHONE,
        "retell_configured": bool(settings.RETELL_API_KEY),
        "agent_id": settings.RETELL_AGENT_ID or "Not set — run setup",
        "websocket_url": f"{llm_ws_url}/{{call_id}}",
        "webhook_url": f"{settings.BASE_URL}/retell-webhook",
        "setup_url": f"{settings.BASE_URL}/retell-setup",
    }


# ── Auto-setup endpoint: POST /retell-setup ───────────────────────────────────

@router.post("/retell-setup")
async def setup_retell_agent():
    """
    One-time setup: Creates a Retell AI agent pointing to this server's
    WebSocket endpoint. Call this once after deployment.
    Returns the agent_id to save in your .env as RETELL_AGENT_ID.
    """
    llm_ws_url = (
        settings.BASE_URL
        .replace("https://", "wss://")
        .replace("http://", "ws://")
        + "/llm-websocket"
    )

    logger.info(f"[SETUP] Creating Retell agent with WSS URL: {llm_ws_url}")

    agent = await retell_service.create_agent(
        llm_websocket_url=llm_ws_url,
        agent_name=f"{settings.COLLEGE_NAME} AI Agent",
        language=_lang(settings.DEFAULT_LANGUAGE),
    )

    if not agent:
        return JSONResponse(
            {"error": "Failed to create Retell agent. Check RETELL_API_KEY."},
            status_code=500,
        )

    agent_id = agent.get("agent_id", "")
    return {
        "status": "success",
        "agent_id": agent_id,
        "message": (
            f"Agent created! Save this in your .env: RETELL_AGENT_ID={agent_id}. "
            f"Then link a phone number to this agent in the Retell dashboard."
        ),
        "websocket_url": llm_ws_url,
        "next_steps": [
            "1. Add RETELL_AGENT_ID to your .env file",
            "2. Go to dashboard.retellai.com → Phone Numbers",
            "3. Import or buy a phone number",
            "4. Link the phone number to this agent",
            "5. Make a test call!",
        ],
    }


# ── Web Call: POST /create-web-call ───────────────────────────────────────────

@router.post("/create-web-call")
async def create_web_call():
    """
    Create a Retell AI web call. Returns an access_token that the browser
    SDK uses to start a voice call directly from the browser (mic + speakers).
    No phone number required — perfect for desktop testing.
    """
    agent_id = settings.RETELL_AGENT_ID
    if not agent_id:
        return JSONResponse(
            {"error": "RETELL_AGENT_ID not set. Run POST /retell-setup first."},
            status_code=400,
        )

    import httpx
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                "https://api.retellai.com/v2/create-web-call",
                headers={
                    "Authorization": f"Bearer {settings.RETELL_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={"agent_id": agent_id},
            )
            if resp.status_code == 201:
                data = resp.json()
                logger.info(f"[WEB-CALL] Created: call_id={data.get('call_id')}")
                return {
                    "access_token": data.get("access_token"),
                    "call_id": data.get("call_id"),
                    "agent_id": data.get("agent_id"),
                }
            else:
                logger.error(f"[WEB-CALL] Failed: {resp.status_code} {resp.text}")
                return JSONResponse(
                    {"error": f"Retell API error: {resp.text}"},
                    status_code=resp.status_code,
                )
    except Exception as e:
        logger.error(f"[WEB-CALL] Error: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)