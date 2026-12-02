"""Browser-facing routes: landing page, health check, and text/voice chat for testing the agent."""

import asyncio
import base64
import logging
from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

from krishi import config
from krishi.agent.sessions import chats
from krishi.speech import tts
from krishi.telephony.stream import active_calls

log = logging.getLogger("krishi.web")
router = APIRouter()

INDEX_HTML = Path(__file__).parent / "static" / "index.html"


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def index() -> str:
    return INDEX_HTML.read_text(encoding="utf-8")


@router.get("/healthz", tags=["ops"])
def health() -> dict:
    return {
        "ok": True,
        "active_calls": len(active_calls),
        "chat_sessions": len(chats),
        "stt": config.STT_PROVIDER,
        "tts": config.TTS_PROVIDER,
    }


def _reply(session_id: str, text: str) -> dict:
    """Blocking: one Gemini turn plus optional TTS. Runs in a worker thread."""
    reply = chats.get(session_id, channel="web").send_message(text).text or ""
    wav = tts.synthesize_wav(reply) if tts.enabled() else b""
    return {
        "transcript": text,
        "reply": reply,
        "audio_wav_b64": base64.b64encode(wav).decode() if wav else None,
    }


@router.post("/api/text", tags=["chat"])
async def chat_text(text: str = Form(...), session_id: str = Form(...)):
    try:
        return await asyncio.to_thread(_reply, session_id, text)
    except Exception as e:
        log.exception("text turn failed")
        return JSONResponse(status_code=502, content={"error": f"Assistant failed: {e}"})


def _transcribe(audio_bytes: bytes) -> str:
    from deepgram import DeepgramClient

    res = DeepgramClient(api_key=config.DEEPGRAM_API_KEY).listen.v1.media.transcribe_file(
        request=audio_bytes,
        model=config.DEEPGRAM_MODEL,
        smart_format=True,
        punctuate=True,
        language=config.DEEPGRAM_LANGUAGE,
    )
    return (res.results.channels[0].alternatives[0].transcript or "").strip()


@router.post("/api/voice", tags=["chat"])
async def chat_voice(audio: UploadFile = File(...), session_id: str = Form(...)):
    """Upload a recording, get the agent's reply (uses Deepgram for transcription)."""
    if not config.DEEPGRAM_API_KEY:
        return JSONResponse(status_code=503, content={"error": "DEEPGRAM_API_KEY is not configured."})
    audio_bytes = await audio.read()
    if not audio_bytes:
        return JSONResponse(status_code=400, content={"error": "empty audio"})
    try:
        transcript = await asyncio.to_thread(_transcribe, audio_bytes)
    except Exception as e:
        log.exception("transcription failed")
        return JSONResponse(status_code=502, content={"error": f"Transcription failed: {e}"})
    if not transcript:
        return JSONResponse(status_code=400, content={"error": "no speech detected"})
    try:
        return await asyncio.to_thread(_reply, session_id, transcript)
    except Exception as e:
        log.exception("voice turn failed")
        return JSONResponse(status_code=502, content={"error": f"Assistant failed: {e}"})
