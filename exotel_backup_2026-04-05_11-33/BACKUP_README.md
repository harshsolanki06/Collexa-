# 📦 Exotel Backup — 2026-04-05

This folder contains a **complete snapshot** of the AI Calling Agent backend
**before** migrating from Exotel to Retell AI.

## What's Inside

| Path | Description |
|------|-------------|
| `app/routers/voice.py` | Exotel IVR + free-speech voice flow (ExoML/XML) |
| `app/services/telephony_service.py` | ExotelService — HMAC validation, ExoML builders, REST API calls |
| `app/config.py` | Settings with EXOTEL_* env vars |
| `app/services/stt.py` | Sarvam AI STT integration |
| `app/services/tts.py` | Sarvam AI TTS integration |
| `app/main.py` | FastAPI app wired for Exotel |
| `requirements.txt` | Dependencies (pre-Retell AI) |
| `.env.template` | Exotel environment variable template |

## How to Restore

If you ever want to go back to Exotel:

1. Copy all files from this folder back to the project root
2. Restore your Exotel credentials in `.env`
3. Run `pip install -r requirements.txt`
4. Start with `uvicorn app.main:app --reload`

## Key Exotel Webhook URLs (from this version)

- **Incoming call**: `POST /voice/incoming`
- **Speech processing**: `POST /voice/process`
- **Call status**: `POST /voice/status`
- **IVR Menu**: `POST /voice/menu`
- **Health check**: `GET /voice/test`

## Telephony Platform

- **Platform**: Exotel
- **STT**: Sarvam AI (Saaras v3)
- **TTS**: Sarvam AI (Bulbul v1)
- **Protocol**: ExoML (XML over HTTP webhooks)
