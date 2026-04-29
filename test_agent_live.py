#!/usr/bin/env python3
"""
Live Voice Agent Tester (Terminal) — No Exotel Required
=======================================================
This script runs the entire AI Voice Agent flow on your computer:
  1. Speaks the greeting (TTS) through your speakers.
  2. Listens to your microphone (STT).
  3. Finds the appropriate keyword answer from the database.
  4. Speaks the answer back to you (TTS).

Usage:
    .venv\\Scripts\\python test_agent_live.py
"""

import sys
import io
import wave
import time
import asyncio
import numpy as np
import httpx

try:
    import numpy as np
    import sounddevice as sd
    from scipy.io import wavfile
    import httpx
except ImportError:
    print("❌ Missing dependencies! Run: pip install sounddevice scipy numpy httpx")
    sys.exit(1)

# Import our backend services directly
from app.config import settings
from app.services.tts import tts_service
from app.services.stt import stt_service
from app.services.nlu import nlu_service
from app.routers.voice import GREETING

# Hardcode API key for isolated testing outside of FastAPI context
SARVAM_API_KEY = "sk_6hlfc2rb_MD8zBOniZxZBFZceSSYYkZkm"

# Audio configs
SAMPLE_RATE = 16000
CHANNELS = 1
DTYPE = "int16"
RECORD_SECONDS = 5
SILENCE_THRESHOLD = 100

# ANSI Colors
class C:
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    DIM    = "\033[2m"
    GREEN  = "\033[92m"
    CYAN   = "\033[96m"
    YELLOW = "\033[93m"

def play_audio_bytes(wav_bytes: bytes):
    """Play WAV bytes directly through speakers."""
    try:
        fs, data = wavfile.read(io.BytesIO(wav_bytes))
        sd.play(data, fs)
        sd.wait()
    except Exception as e:
        print(f"Failed to play audio: {e}")

def record_audio(duration: int) -> bytes:
    """Record microphone and return WAV bytes."""
    print(f"{C.YELLOW}🔴 Listening for {duration} seconds... speak now!{C.RESET}")
    audio = sd.rec(int(SAMPLE_RATE * duration), samplerate=SAMPLE_RATE, channels=CHANNELS, dtype=DTYPE)
    sd.wait()
    
    # Check silence (Disabled to force recording)
    # if int(np.abs(audio).mean()) < SILENCE_THRESHOLD:
    #     return b""
        
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(audio.tobytes())
    return buf.getvalue()

async def transcribe(wav_bytes: bytes, lang: str) -> str:
    """Upload WAV buffer via REST API STT."""
    try:
        url = "https://api.sarvam.ai/speech-to-text"
        headers = {"api-subscription-key": SARVAM_API_KEY}
        files = {
            "file": ("chunk.wav", wav_bytes, "audio/wav")
        }
        data = {
            "model": "saaras:v3",
            "language_code": lang,
            "mode": "transcribe"
        }
        
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, headers=headers, files=files, data=data)
            resp.raise_for_status()
            
            transcript = resp.json().get("transcript", "").strip()
            return transcript
            
    except Exception as e:
        print(f"STT Error: {e}")
        return ""

async def main():
    print(f"\n{C.BOLD}{C.CYAN}═══ 🤖 LIVE AI AGENT TESTER (Local Mic & Speaker) ═══{C.RESET}\n")
    print(f"Make sure to keep the FastAPI server running (uvicorn) so I can ask it for answers!\n")
    
    lang = "en-IN"
    college = settings.COLLEGE_NAME
    
    # Re-initialize DB context for NLU
    from app.db import init_models
    await init_models()
    
    # 1. Start with greeting
    greeting_text = GREETING.get(lang, GREETING["en-IN"]).format(college=college)
    print(f"🗣️  Agent: {C.GREEN}{greeting_text}{C.RESET}")
    
    greeting_audio = await synthesize_tts_local(greeting_text, lang)
    if greeting_audio:
        play_audio_bytes(greeting_audio)
    else:
        print("❌ TTS failed. Check Sarvam API key.")
    
    while True:
        # 2. Record caller
        wav_bytes = record_audio(RECORD_SECONDS)
        
        if not wav_bytes:
            print(f"🤫 {C.DIM}Silence detected. Closing test.{C.RESET}\n")
            break
            
        print(f"⚙️  Transcribing...")
        transcript = await transcribe(wav_bytes, lang)
        
        if not transcript:
            print("❌ Nothing transcribed. Try again.")
            continue
            
        print(f"👤 You: {C.CYAN}{transcript}{C.RESET}")
        
        # 3. Detect Keywords using NLU Service
        result = await nlu_service.predict_intent(transcript, lang)
        intent = result.get("intent", "unknown")
        answer = result.get("answer", "I am sorry, I do not understand.")
        
        if intent == "goodbye" or "bye" in transcript.lower():
            bye_text = "Goodbye! Have a great day."
            print(f"🗣️  Agent: {C.GREEN}{bye_text}{C.RESET}\n")
            bye_audio = await synthesize_tts_local(bye_text, lang)
            if bye_audio:
                play_audio_bytes(bye_audio)
            break
            
        print(f"🧠 Intent Matched: {C.BOLD}{intent}{C.RESET}")
        print(f"🗣️  Agent: {C.GREEN}{answer}{C.RESET}")
        
        # 4. Speak Answer
        print(f"🔊 Generating audio response...")
        answer_audio = await synthesize_tts_local(answer, lang)
        if answer_audio:
            play_audio_bytes(answer_audio)
            
        time.sleep(0.5)

async def synthesize_tts_local(text, lang):
    """Local helper to hit Sarvam TTS directly."""
    headers = {"api-subscription-key": SARVAM_API_KEY, "Content-Type": "application/json"}
    payload = {
        "text": text,
        "target_language_code": lang,
        "speaker": "shubh",
        "model": "bulbul:v3",
        "pace": 1.1,
        "speech_sample_rate": 8000,
        "output_audio_codec": "wav"
    }
    url = "https://api.sarvam.ai/text-to-speech/stream"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            return resp.content
    except Exception as e:
        print(f"TTS Error: {e}")
        return None

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n✅ Session ended.")
