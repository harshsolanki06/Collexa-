"""
voice.py — AI Voice Agent (IVR + Free Speech Flow)
====================================================
Complete call flow:

  1. Caller dials Exotel number
  2. /voice/incoming  → IVR menu (<Gather> for 1 digit)
       Press 1  → Admissions information
       Press 2  → Fees & financial aid
       Press 3  → Office hours / timings
       Press 4  → Location & directions
       Press 5  → Connect to facility staff
  3. /voice/menu     → routes digit to TTS FAQ answer or live transfer
  4. (Fallback)       → free-speech <Record> if no key pressed
  5. /voice/process  → Sarvam STT → NLU → TTS → loop

No LLM used — responses from FAQ database / keyword matching.
TTS: Sarvam AI Bulbul v1  |  STT: Sarvam AI Saaras v3
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from datetime import datetime
import asyncio
import logging
import time

from app.db import AsyncSessionLocal
from app.models import CallLog
from app.services.telephony_service import telephony_service
from app.services.stt import stt_service
from app.services.tts import tts_service
from app.services.nlu import nlu_service
from app.config import settings

router = APIRouter()
logger = logging.getLogger(__name__)


# ── Static response texts (EN / HI / MR) ─────────────────────────────────────

GREETING = {
    "en-IN": (
        f"Hello! Welcome to {{college}}. "
        f"I am your AI assistant. "
        f"Please speak your question after the beep."
    ),
    "hi-IN": (
        f"नमस्ते! {{college}} में आपका स्वागत है। "
        f"मैं आपका AI सहायक हूँ। "
        f"कृपया बीप के बाद अपना प्रश्न बोलें।"
    ),
    "mr-IN": (
        f"नमस्कार! {{college}} मध्ये आपले स्वागत आहे। "
        f"मी आपला AI सहाय्यक आहे। "
        f"कृपया बीप नंतर आपला प्रश्न सांगा।"
    ),
}

FOLLOWUP = {
    "en-IN": "Is there anything else I can help you with? Please speak after the beep, or stay silent to end the call.",
    "hi-IN": "क्या मैं आपकी और कोई मदद कर सकता हूँ? कृपया बीप के बाद बोलें।",
    "mr-IN": "मी तुमची आणखी काही मदत करू शकतो का? कृपया बीप नंतर बोला।",
}

GOODBYE = {
    "en-IN": "Thank you for calling! Have a great day! Goodbye!",
    "hi-IN": "कॉल करने के लिए धन्यवाद! आपका दिन शुभ हो! अलविदा!",
    "mr-IN": "कॉल केल्याबद्दल धन्यवाद! आपला दिवस चांगला जावो! अलविदा!",
}

NO_INPUT = {
    "en-IN": "I did not hear you. Could you please repeat your question after the beep?",
    "hi-IN": "मुझे आपकी बात सुनाई नहीं दी। कृपया बीप के बाद दोबारा बोलें।",
    "mr-IN": "मला तुमचे ऐकू आले नाही. कृपया बीप नंतर पुन्हा बोला.",
}

TRANSFER_MSG = {
    "en-IN": "Let me connect you with our staff. Please hold.",
    "hi-IN": "मैं आपको हमारे कर्मचारी से जोड़ रहा हूँ। कृपया रुकें।",
    "mr-IN": "मी तुम्हाला आमच्या कर्मचाऱ्यांशी जोडतो. थांबा.",
}

# ── IVR Menu ──────────────────────────────────────────────────────────────────

MENU_PROMPT = {
    "en-IN": (
        "Welcome to {college}. "
        "Press 1 for Admissions information. "
        "Press 2 for Fees and financial details. "
        "Press 3 for Office hours and timings. "
        "Press 4 for Location and directions. "
        "Press 5 to speak with our faculty or staff. "
        "Press any key to repeat this menu."
    ),
    "hi-IN": (
        "{college} में आपका स्वागत है। "
        "प्रवेश जानकारी के लिए 1 दबाएं। "
        "फीस जानकारी के लिए 2 दबाएं। "
        "कार्यालय समय के लिए 3 दबाएं। "
        "स्थान और दिशा के लिए 4 दबाएं। "
        "हमारे कर्मचारी से बात करने के लिए 5 दबाएं।"
    ),
    "mr-IN": (
        "{college} मध्ये आपले स्वागत आहे। "
        "प्रवेश माहितीसाठी 1 दाबा। "
        "शुल्क माहितीसाठी 2 दाबा। "
        "कार्यालय वेळांसाठी 3 दाबा। "
        "स्थान आणि दिशांसाठी 4 दाबा। "
        "आमच्या कर्मचाऱ्यांशी बोलण्यासाठी 5 दाबा।"
    ),
}

# Per-digit FAQ answers used if we can't look up the DB at menu time
MENU_ANSWERS = {
    "1": {
        "en-IN": (
            "For admissions to {college}, please visit our admissions office "
            "during {hours}. You can also call us at {phone} for detailed "
            "information about specific courses and requirements."
        ),
        "hi-IN": (
            "{college} में प्रवेश के लिए, {hours} के दौरान हमारे प्रवेश "
            "कार्यालय में जाएं। विस्तृत जानकारी के लिए {phone} पर कॉल करें।"
        ),
        "mr-IN": (
            "{college} मध्ये प्रवेशासाठी, {hours} दरम्यान आमच्या प्रवेश "
            "कार्यालयात भेट द्या. तपशीलांसाठी {phone} वर संपर्क करा."
        ),
    },
    "2": {
        "en-IN": (
            "Course fees vary by program. Please contact our fees office at {phone} "
            "or visit during {hours} for the detailed fee structure."
        ),
        "hi-IN": (
            "पाठ्यक्रम शुल्क कार्यक्रम के अनुसार भिन्न होता है। {phone} पर "
            "फीस कार्यालय से संपर्क करें या {hours} में जाएं।"
        ),
        "mr-IN": (
            "अभ्यासक्रम शुल्क कार्यक्रमानुसार बदलते. {phone} वर शुल्क "
            "कार्यालयाशी संपर्क करा किंवा {hours} दरम्यान भेट द्या."
        ),
    },
    "3": {
        "en-IN": (
            "Our office hours are {hours}. You can visit us during these hours "
            "or call {phone} for any inquiries."
        ),
        "hi-IN": (
            "हमारे कार्यालय का समय {hours} है। इस समय के दौरान मिलें "
            "या {phone} पर कॉल करें।"
        ),
        "mr-IN": (
            "आमचे कार्यालय वेळ {hours} आहे. या वेळेत भेट द्या "
            "किंवा {phone} वर संपर्क करा."
        ),
    },
    "4": {
        "en-IN": (
            "{college} campus is located at our main campus address. "
            "For detailed directions, please call us at {phone}."
        ),
        "hi-IN": (
            "{college} हमारे मुख्य परिसर में स्थित है। "
            "दिशाओं के लिए {phone} पर कॉल करें।"
        ),
        "mr-IN": (
            "{college} आमच्या मुख्य कॅम्पसमध्ये आहे. "
            "दिशांसाठी {phone} वर संपर्क करा."
        ),
    },
}


# ── Helpers ───────────────────────────────────────────────────────────────────

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def _get_params(request: Request, form_data: dict) -> dict:
    params = dict(request.query_params)
    params.update(form_data)
    return params


def _is_precall(params: dict) -> bool:
    return (params.get("CallType", "") or params.get("Status", "")) == "call-attempt"


def _lang(code: str) -> str:
    """Normalise language code to one we have texts for."""
    if code in ("en-IN", "en-US", "en-GB"):
        return "en-IN"
    if code.startswith("hi"):
        return "hi-IN"
    if code.startswith("mr"):
        return "mr-IN"
    return "en-IN"


async def _play_or_say(text: str, language_code: str, stable: bool = False) -> str:
    """
    Generate TTS audio via Sarvam and return an ExoML <Play> tag.
    Falls back to <Say> tag if TTS generation fails.
    """
    try:
        if stable:
            audio_path = await tts_service.synthesize_stable(text, language_code)
        else:
            audio_path = await tts_service.synthesize_to_file(text, language_code)

        if audio_path:
            full_url = f"{settings.BASE_URL}{audio_path}"
            logger.info(f"TTS Play URL: {full_url}")
            return f"<Play>{full_url}</Play>"
    except Exception as e:
        logger.warning(f"TTS failed, falling back to <Say>: {e}")

    # Fallback — Exotel reads the text using its own built-in TTS
    return f"<Say>{text}</Say>"


def _record_tag() -> str:
    """Standard <Record> tag — sends audio to /voice/process.

    maxLength=15  — 15 s cap (callers rarely speak longer; keeps STT fast)
    timeout=3     — end recording 3 s after silence (was 5 s → saves 2 s per turn)
    """
    return (
        f'<Record action="{settings.BASE_URL}/voice/process" '
        f'method="POST" '
        f'maxLength="15" '
        f'timeout="3" '
        f'playBeep="true" '
        f'transcribe="false"/>'
    )


def _gather_tag(inner_say: str) -> str:
    """<Gather> tag that captures a single DTMF keypress.

    - numDigits=1  → respond as soon as one key is pressed
    - timeout=8    → wait 8 s for keypress before falling back to <Record>
    - action       → /voice/menu handles the pressed digit
    The inner <Say> is read aloud while Exotel waits for the digit.
    """
    return (
        f'<Gather action="{settings.BASE_URL}/voice/menu" '
        f'method="POST" '
        f'numDigits="1" '
        f'timeout="8">'
        f'<Say>{inner_say}</Say>'
        f'</Gather>'
    )


# ── Pre-generate static audio at startup ─────────────────────────────────────

async def pre_generate_static_audio():
    """
    Pre-warm the TTS cache for:
      - Greeting, goodbye, follow-up, and no-input prompts (all languages)
      - All FAQ answers currently in the database

    Called from main.py on startup. After this completes every in-call TTS
    response is served directly from disk (~0 ms) instead of calling the
    Sarvam API (2-4 s). Uses asyncio.gather for concurrent pre-warming.
    """
    from app.db import AsyncSessionLocal
    from app.models import FAQ
    from sqlalchemy.future import select

    college = settings.COLLEGE_NAME

    # Build list of (text, lang) pairs to pre-warm
    tasks = []
    for lang_code in ["en-IN", "hi-IN", "mr-IN"]:
        tasks.append(tts_service.synthesize_stable(
            GREETING.get(lang_code, GREETING["en-IN"]).format(college=college), lang_code))
        tasks.append(tts_service.synthesize_stable(
            GOODBYE.get(lang_code, GOODBYE["en-IN"]), lang_code))
        tasks.append(tts_service.synthesize_stable(
            FOLLOWUP.get(lang_code, FOLLOWUP["en-IN"]), lang_code))
        tasks.append(tts_service.synthesize_stable(
            NO_INPUT.get(lang_code, NO_INPUT["en-IN"]), lang_code))

    # Also pre-warm every active FAQ answer from the database
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(FAQ).where(FAQ.is_active == True))
            faqs = result.scalars().all()
            for faq in faqs:
                faq_lang = f"{faq.language}-IN" if "-" not in faq.language else faq.language
                faq_lang = _lang(faq_lang)
                followup = FOLLOWUP.get(faq_lang, FOLLOWUP["en-IN"])
                full_speech = f"{faq.answer} {followup}"
                tasks.append(tts_service.synthesize_stable(full_speech, faq_lang))
            logger.info(f"Pre-warming TTS for {len(faqs)} FAQ answers...")
    except Exception as e:
        logger.warning(f"Could not pre-warm FAQ audio: {e}")

    # Run all TTS generations concurrently
    results = await asyncio.gather(*tasks, return_exceptions=True)
    ok = sum(1 for r in results if isinstance(r, str))
    logger.info(f"TTS pre-warm complete: {ok}/{len(tasks)} files ready.")


# ── Route 1: /voice/incoming ─────────────────────────────────────────────────

@router.api_route("/voice/incoming", methods=["GET", "POST"])
async def handle_incoming_call(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Exotel hits this when a call arrives.
    Presents IVR menu: Press 1-4 for FAQs, Press 5 to reach facility staff.
    If no key is pressed within timeout, falls back to free-speech <Record>.
    """
    try:
        form_data = {}
        if request.method == "POST":
            form_data = {k: v for k, v in (await request.form()).items()}

        params      = _get_params(request, form_data)
        call_sid    = params.get("CallSid", "")
        from_number = params.get("From") or params.get("CallFrom", "")
        to_number   = params.get("To")   or params.get("CallTo",   "")
        call_type   = params.get("CallType", "") or params.get("Status", "")

        logger.info(f"[INCOMING] CallSid={call_sid} from={from_number} type={call_type}")

        # Persist call log only for real calls (not call-attempt pre-validation)
        if not _is_precall(params):
            result = await db.execute(select(CallLog).where(CallLog.call_sid == call_sid))
            call_log = result.scalars().first()
            if not call_log:
                db.add(CallLog(
                    call_sid=call_sid,
                    from_number=from_number,
                    to_number=to_number,
                    call_status="in-progress",
                    started_at=datetime.utcnow(),
                ))
                await db.commit()

        lang    = _lang(settings.DEFAULT_LANGUAGE or "en-IN")
        college = settings.COLLEGE_NAME
        hours   = settings.OFFICE_HOURS
        phone   = settings.COLLEGE_PHONE

        # Build IVR menu prompt text
        menu_text = MENU_PROMPT.get(lang, MENU_PROMPT["en-IN"]).format(
            college=college, hours=hours, phone=phone
        )

        # <Gather> captures one digit → /voice/menu
        # Fallback <Record> fires if caller presses nothing within timeout
        gather_tag = _gather_tag(menu_text)

        exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  {gather_tag}
  <!-- Fallback: no key pressed — switch to free-speech mode -->
  <Say>We did not receive your input. Please speak your question after the beep.</Say>
  {_record_tag()}
  <Say>We did not hear you. Thank you for calling {college}. Goodbye!</Say>
  <Hangup/>
</Response>"""

        logger.info(f"[INCOMING] Returning IVR menu ExoML for {call_sid}")
        return Response(content=exoml, media_type="application/xml")

    except Exception as e:
        logger.error(f"[INCOMING] Error: {e}", exc_info=True)
        return Response(
            content=telephony_service.create_error_response(),
            media_type="application/xml",
        )


# ── Route 1b: /voice/menu ─────────────────────────────────────────────────────

@router.api_route("/voice/menu", methods=["GET", "POST"])
async def handle_menu_input(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Handles DTMF digit from the IVR <Gather>.

    Digits:
      1 → Admissions information
      2 → Fees & financial details
      3 → Office hours / timings
      4 → Location & directions
      5 → Live transfer to facility staff
      * → Repeat the main menu
    """
    try:
        form_data = {}
        if request.method == "POST":
            form_data = {k: v for k, v in (await request.form()).items()}

        params   = _get_params(request, form_data)
        call_sid = params.get("CallSid", "")
        digit    = (params.get("Digits") or "").strip()

        logger.info(f"[MENU] CallSid={call_sid} digit={digit!r}")

        lang    = _lang(settings.DEFAULT_LANGUAGE or "en-IN")
        college = settings.COLLEGE_NAME
        hours   = settings.OFFICE_HOURS
        phone   = settings.COLLEGE_PHONE

        # ── Digit 5: Transfer to facility ──────────────────────────────────────
        if digit == "5":
            transfer_text = TRANSFER_MSG.get(lang, TRANSFER_MSG["en-IN"])
            play_tag = await _play_or_say(transfer_text, lang, stable=True)
            logger.info(f"[MENU] Transferring {call_sid} to facility {phone}")

            # Update call log
            result = await db.execute(select(CallLog).where(CallLog.call_sid == call_sid))
            call_log = result.scalars().first()
            if call_log:
                call_log.was_transferred = True
                call_log.transfer_reason = "Caller pressed 5 — connect to facility"
                call_log.transferred_to  = phone
                await db.commit()

            return Response(
                content=telephony_service.create_transfer_response(phone, lang),
                media_type="application/xml",
            )

        # ── Digits 1-4: FAQ answer ─────────────────────────────────────────────
        if digit in ("1", "2", "3", "4"):
            # Try to look up from the DB first (keeps answers in sync with admin edits)
            intent_map = {"1": "admission", "2": "fees", "3": "timings", "4": "location"}
            intent = intent_map[digit]

            from app.models import FAQ
            faq_answer = None
            try:
                result = await db.execute(
                    select(FAQ).where(FAQ.intent == intent, FAQ.is_active == True)
                )
                faq = result.scalars().first()
                if faq:
                    faq_answer = faq.answer
            except Exception as e:
                logger.warning(f"[MENU] DB lookup failed for intent={intent}: {e}")

            # Fall back to hardcoded answers if DB has nothing
            if not faq_answer:
                template = MENU_ANSWERS[digit].get(lang, MENU_ANSWERS[digit]["en-IN"])
                faq_answer = template.format(college=college, hours=hours, phone=phone)

            # Append follow-up prompt so caller can press another key
            followup = FOLLOWUP.get(lang, FOLLOWUP["en-IN"])
            menu_text = MENU_PROMPT.get(lang, MENU_PROMPT["en-IN"]).format(
                college=college, hours=hours, phone=phone
            )
            full_speech = f"{faq_answer} {followup}"
            play_tag = await _play_or_say(full_speech, lang, stable=False)

            # After answering, re-present menu so caller can press another key
            gather_tag = _gather_tag(menu_text)

            exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  {play_tag}
  {gather_tag}
  <Say>Thank you for calling {college}. Goodbye!</Say>
  <Hangup/>
</Response>"""
            logger.info(f"[MENU] Answered intent={intent} for {call_sid}")
            return Response(content=exoml, media_type="application/xml")

        # ── Any other key / no digit: repeat the menu ──────────────────────────
        menu_text = MENU_PROMPT.get(lang, MENU_PROMPT["en-IN"]).format(
            college=college, hours=hours, phone=phone
        )
        gather_tag = _gather_tag(menu_text)

        exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  {gather_tag}
  <Say>Thank you for calling {college}. Goodbye!</Say>
  <Hangup/>
</Response>"""
        logger.info(f"[MENU] Repeating menu for digit={digit!r} call={call_sid}")
        return Response(content=exoml, media_type="application/xml")

    except Exception as e:
        logger.error(f"[MENU] Error: {e}", exc_info=True)
        return Response(
            content=telephony_service.create_error_response(),
            media_type="application/xml",
        )


# ── Route 2: /voice/process ──────────────────────────────────────────────────

@router.api_route("/voice/process", methods=["GET", "POST"])
async def process_speech(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Exotel calls this after the <Record> finishes with the RecordingUrl.
    Pipeline: download → STT → NLU → TTS → ExoML response
    """
    try:
        form_data = {}
        if request.method == "POST":
            form_data = {k: v for k, v in (await request.form()).items()}

        params        = _get_params(request, form_data)
        call_sid      = params.get("CallSid", "")
        recording_url = params.get("RecordingUrl", "").strip()

        logger.info(f"[PROCESS] CallSid={call_sid} RecordingUrl={recording_url}")

        # Fetch call log
        result   = await db.execute(select(CallLog).where(CallLog.call_sid == call_sid))
        call_log = result.scalars().first()
        if not call_log:
            logger.error(f"[PROCESS] No call log found for {call_sid}")
            return Response(
                content=telephony_service.create_error_response(),
                media_type="application/xml",
            )

        # ── Step 1: STT ────────────────────────────────────────────────────────
        transcript = ""
        lang       = _lang(settings.DEFAULT_LANGUAGE or "en-IN")  # default
        t0 = time.monotonic()

        if recording_url:
            call_log.audio_url = recording_url
            logger.info(f"[PROCESS] Sending to Sarvam STT: {recording_url}")
            stt_result = await stt_service.transcribe_audio_url(recording_url, lang)
            transcript = stt_result.get("transcript", "").strip()
            lang       = _lang(stt_result.get("language_detected", lang))
            call_log.transcript        = transcript
            call_log.language_detected = lang
            call_log.confidence_score  = stt_result.get("confidence", 0.0)
            logger.info(
                f"[PROCESS] STT done in {(time.monotonic()-t0)*1000:.0f} ms "
                f"[{lang}]: {transcript!r}"
            )

        # ── Step 2: No speech detected ─────────────────────────────────────────
        if not transcript:
            no_input_text = NO_INPUT.get(lang, NO_INPUT["en-IN"])
            play_tag = await _play_or_say(no_input_text, lang, stable=True)
            await db.commit()

            exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  {play_tag}
  {_record_tag()}
  <Say>Thank you for calling. Goodbye!</Say>
  <Hangup/>
</Response>"""
            return Response(content=exoml, media_type="application/xml")

        # ── Step 3: Goodbye detection ──────────────────────────────────────────
        if telephony_service.detect_goodbye(transcript):
            logger.info(f"[PROCESS] Goodbye detected for {call_sid}")
            call_log.call_status = "completed"
            call_log.ended_at    = datetime.utcnow()
            await db.commit()

            bye_text = GOODBYE.get(lang, GOODBYE["en-IN"])
            play_tag = await _play_or_say(bye_text, lang, stable=True)

            exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  {play_tag}
  <Hangup/>
</Response>"""
            return Response(content=exoml, media_type="application/xml")

        # ── Step 4: NLU keyword matching → FAQ answer ─────────────────────────
        logger.info(f"[PROCESS] Running NLU for: {transcript!r}")
        nlu_result = await nlu_service.predict_intent(transcript, lang)
        intent     = nlu_result.get("intent", "unknown")
        ai_answer  = nlu_result.get("answer", "")
        transfer   = nlu_result.get("should_transfer", False)

        call_log.matched_intent = intent
        call_log.matched_answer = ai_answer
        logger.info(f"[PROCESS] Intent={intent} transfer={transfer}")

        # ── Step 5: Human transfer ─────────────────────────────────────────────
        if transfer:
            call_log.was_transferred = True
            call_log.transfer_reason = nlu_result.get("transfer_reason", "Unknown query")
            call_log.transferred_to  = settings.COLLEGE_PHONE
            await db.commit()
            return Response(
                content=telephony_service.create_transfer_response(settings.COLLEGE_PHONE, lang),
                media_type="application/xml",
            )

        await db.commit()

        # ── Step 6: TTS — answer + follow-up prompt ───────────────────────────
        college      = settings.COLLEGE_NAME
        followup     = FOLLOWUP.get(lang, FOLLOWUP["en-IN"])
        full_speech  = f"{ai_answer} {followup}"

        t_tts = time.monotonic()
        play_tag = await _play_or_say(full_speech, lang, stable=False)
        logger.info(f"[PROCESS] TTS done in {(time.monotonic()-t_tts)*1000:.0f} ms")
        logger.info(f"[PROCESS] Total pipeline {(time.monotonic()-t0)*1000:.0f} ms for {call_sid}")

        exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  {play_tag}
  {_record_tag()}
  <Say>Thank you for calling {college}. Goodbye!</Say>
  <Hangup/>
</Response>"""

        logger.info(f"[PROCESS] Returning answer ExoML for {call_sid}")
        return Response(content=exoml, media_type="application/xml")

    except Exception as e:
        logger.error(f"[PROCESS] Error: {e}", exc_info=True)
        return Response(
            content=telephony_service.create_error_response(),
            media_type="application/xml",
        )


# ── Route 3: /voice/status ───────────────────────────────────────────────────

@router.api_route("/voice/status", methods=["GET", "POST"])
async def handle_call_status(request: Request, db: AsyncSession = Depends(get_db)):
    """Exotel status callback — update call log when call ends."""
    try:
        form_data = {}
        if request.method == "POST":
            form_data = {k: v for k, v in (await request.form()).items()}

        params   = _get_params(request, form_data)
        call_sid = params.get("CallSid", "")
        status   = params.get("Status") or params.get("CallType", "")
        duration = (
            params.get("Duration")
            or params.get("CallDuration")
            or params.get("DialCallDuration")
        )

        logger.info(f"[STATUS] CallSid={call_sid} status={status}")

        result   = await db.execute(select(CallLog).where(CallLog.call_sid == call_sid))
        call_log = result.scalars().first()
        if call_log:
            call_log.call_status = status
            if duration:
                try:
                    call_log.call_duration = int(duration)
                except (ValueError, TypeError):
                    pass
            if status in ("completed", "failed", "busy", "no-answer"):
                call_log.ended_at = datetime.utcnow()
            await db.commit()

        return {"status": "success"}

    except Exception as e:
        logger.error(f"[STATUS] Error: {e}")
        return {"status": "error", "message": str(e)}


# ── Route 4: /voice/test ─────────────────────────────────────────────────────

@router.get("/voice/test")
async def test_voice_endpoint():
    return {
        "status": "AI Voice Agent running",
        "mode": "Free Speech (Sarvam STT + Keyword NLU + Sarvam TTS)",
        "base_url": settings.BASE_URL,
        "college_name": settings.COLLEGE_NAME,
        "college_phone": settings.COLLEGE_PHONE,
        "sarvam_configured": bool(settings.SARVAM_API_KEY),
        "exotel_configured": bool(settings.EXOTEL_ACCOUNT_SID),
        "webhook": {
            "incoming": f"{settings.BASE_URL}/voice/incoming",
            "process":  f"{settings.BASE_URL}/voice/process",
            "status":   f"{settings.BASE_URL}/voice/status",
        },
    }