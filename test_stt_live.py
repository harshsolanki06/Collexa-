#!/usr/bin/env python3
"""
Live Microphone STT Test — Sarvam AI Saaras v3
================================================
Records audio in chunks from your microphone, sends each chunk to Sarvam AI,
and prints the transcript live on the terminal.

Usage:
    python test_stt_live.py
    python test_stt_live.py --lang hi-IN      # Hindi
    python test_stt_live.py --chunk 5          # 5-second chunks (default: 4s)
    python test_stt_live.py --device           # list available mic devices

Press  Ctrl+C  to stop.
"""

import argparse
import io
import os
import sys
import time
import wave
from datetime import datetime

# ── Dependency checks ──────────────────────────────────────────────────────────
try:
    import numpy as np
    import sounddevice as sd
    from scipy.io.wavfile import write as wav_write
except ImportError:
    print("\n❌  Missing audio libraries. Run:\n")
    print("    pip install sounddevice scipy numpy\n")
    sys.exit(1)

try:
    from sarvamai import SarvamAI
except ImportError:
    print("\n❌  Missing Sarvam SDK. Run:\n")
    print("    pip install sarvamai\n")
    sys.exit(1)


# ── Configuration ──────────────────────────────────────────────────────────────
SARVAM_API_KEY = "sk_6hlfc2rb_MD8zBOniZxZBFZceSSYYkZkm"
SAMPLE_RATE    = 16000   # Hz — good quality for STT
CHANNELS       = 1       # Mono
DTYPE          = "int16"


# ── ANSI colours ───────────────────────────────────────────────────────────────
class C:
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    GREEN  = "\033[92m"
    CYAN   = "\033[96m"
    YELLOW = "\033[93m"
    RED    = "\033[91m"
    DIM    = "\033[2m"
    BLUE   = "\033[94m"


def banner():
    print(f"""
{C.BOLD}{C.CYAN}╔══════════════════════════════════════════════════════╗
║   🎙️  Live STT Test  —  Sarvam AI  Saaras v3          ║
╚══════════════════════════════════════════════════════╝{C.RESET}
""")

def list_devices():
    print(f"\n{C.CYAN}Available audio input devices:{C.RESET}\n")
    devices = sd.query_devices()
    for i, d in enumerate(devices):
        if d["max_input_channels"] > 0:
            marker = f"{C.GREEN}▶ {C.RESET}" if i == sd.default.device[0] else "  "
            print(f"  {marker}{C.BOLD}{i:2d}{C.RESET}  {d['name']}")
    print()


def record_chunk(duration_s: int) -> np.ndarray:
    """Capture `duration_s` seconds of PCM audio from the default mic."""
    frames = int(SAMPLE_RATE * duration_s)
    audio = sd.rec(frames, samplerate=SAMPLE_RATE, channels=CHANNELS, dtype=DTYPE)
    sd.wait()
    return audio


def audio_to_wav_bytes(audio: np.ndarray) -> bytes:
    """Convert numpy PCM array → in-memory WAV bytes."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)          # int16 = 2 bytes
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(audio.tobytes())
    buf.seek(0)
    return buf.read()


def transcribe(client: SarvamAI, wav_bytes: bytes, lang: str) -> str:
    """Send WAV bytes to Sarvam and return transcript string."""
    audio_file = io.BytesIO(wav_bytes)
    audio_file.name = "chunk.wav"
    try:
        response = client.speech_to_text.transcribe(
            file=audio_file,
            model="saaras:v3",
            mode="transcribe",
            language_code=lang,
        )
        return getattr(response, "transcript", "").strip()
    except Exception as e:
        return f"[ERROR: {e}]"


def is_silent(audio: np.ndarray, threshold: int = 300) -> bool:
    """Return True if the chunk is below the silence threshold (no speech)."""
    return int(np.abs(audio).mean()) < threshold


# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Live mic STT using Sarvam AI")
    parser.add_argument("--lang",   default="en-IN", help="BCP-47 language code (default: en-IN)")
    parser.add_argument("--chunk",  type=int, default=4, help="Recording chunk size in seconds (default: 4)")
    parser.add_argument("--device", action="store_true", help="List audio input devices and exit")
    args = parser.parse_args()

    if args.device:
        list_devices()
        return

    banner()

    # Validate API key
    if not SARVAM_API_KEY or SARVAM_API_KEY == "YOUR_KEY_HERE":
        print(f"{C.RED}❌  SARVAM_API_KEY is not set in this script.{C.RESET}")
        sys.exit(1)

    client = SarvamAI(api_subscription_key=SARVAM_API_KEY)

    print(f"  {C.DIM}Language  :{C.RESET} {C.BOLD}{args.lang}{C.RESET}")
    print(f"  {C.DIM}Chunk size:{C.RESET} {C.BOLD}{args.chunk}s{C.RESET}")
    print(f"  {C.DIM}Model     :{C.RESET} {C.BOLD}saaras:v3{C.RESET}")
    print(f"\n{C.YELLOW}  Press Ctrl+C to stop.{C.RESET}\n")
    print(f"{'─' * 56}")
    print(f"  {'TIME':8s}  TRANSCRIPT")
    print(f"{'─' * 56}")

    chunk_count = 0
    total_words = 0

    try:
        while True:
            chunk_count += 1
            ts = datetime.now().strftime("%H:%M:%S")

            # Recording indicator
            print(f"\r  {C.DIM}{ts}{C.RESET}  {C.YELLOW}🔴 Recording...{C.RESET}", end="", flush=True)
            audio = record_chunk(args.chunk)

            # Skip silent chunks
            if is_silent(audio):
                print(f"\r  {C.DIM}{ts}{C.RESET}  {C.DIM}(silence — skipped){C.RESET}      ", flush=True)
                continue

            # Transcribing indicator
            print(f"\r  {C.DIM}{ts}{C.RESET}  {C.CYAN}⚙  Transcribing...{C.RESET}       ", end="", flush=True)
            t0 = time.time()

            wav_bytes  = audio_to_wav_bytes(audio)
            transcript = transcribe(client, wav_bytes, args.lang)
            elapsed    = time.time() - t0

            if transcript.startswith("[ERROR"):
                print(f"\r  {C.DIM}{ts}{C.RESET}  {C.RED}{transcript}{C.RESET}           ")
            elif transcript:
                words = len(transcript.split())
                total_words += words
                print(f"\r  {C.DIM}{ts}{C.RESET}  {C.GREEN}{C.BOLD}{transcript}{C.RESET}  "
                      f"{C.DIM}({elapsed:.1f}s){C.RESET}             ")
            else:
                print(f"\r  {C.DIM}{ts}{C.RESET}  {C.DIM}(no speech detected){C.RESET}          ")

    except KeyboardInterrupt:
        print(f"\n{'─' * 56}")
        print(f"\n  {C.GREEN}✅  Session ended.{C.RESET}")
        print(f"  Chunks recorded : {chunk_count}")
        print(f"  Total words     : {total_words}")
        print()


if __name__ == "__main__":
    main()
