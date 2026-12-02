"""Krishi Mitra — FastAPI entry point.

Run locally:  uvicorn app:app --reload
The phone pipeline needs a long-running server (WebSockets); see README "Deploy".
"""
import asyncio
import base64
import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, Request, UploadFile, WebSocket
from fastapi.responses import HTMLResponse, JSONResponse, Response
from twilio.twiml.voice_response import VoiceResponse

from krishi import config, phone, security, tts
from krishi.sessions import chats

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("krishi")

TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), "templates", "index.html")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    missing = [k for k in ("GEMINI_API_KEY", "DEEPGRAM_API_KEY", "DATAGOV_API_KEY") if not getattr(config, k)]
    if missing:
        log.warning("Missing configuration: %s", ", ".join(missing))
    filler_task = asyncio.create_task(phone.prepare_fillers())
    yield
    filler_task.cancel()


app = FastAPI(title="Krishi Mitra", lifespan=lifespan)


# ---------------- web ----------------

@app.get("/", response_class=HTMLResponse)
def index():
    with open(TEMPLATE_PATH, encoding="utf-8") as f:
        return f.read()


@app.get("/healthz")
def health():
    return {"ok": True, "active_calls": len(phone.active_calls), "chat_sessions": len(chats)}


def _reply(session_id: str, text: str) -> dict:
    """Blocking: Gemini turn + optional TTS. Runs in a worker thread."""
    reply = chats.get(session_id, channel="web").send_message(text).text or ""
    wav = tts.synthesize_wav(reply) if tts.enabled() else b""
    return {"transcript": text, "reply": reply,
            "audio_wav_b64": base64.b64encode(wav).decode() if wav else None}


@app.post("/api/text")
async def handle_text(text: str = Form(...), session_id: str = Form(...)):
    try:
        return await asyncio.to_thread(_reply, session_id, text)
    except Exception as e:  # noqa: BLE001
        log.exception("text turn failed")
        return JSONResponse(status_code=502, content={"error": f"Assistant failed: {e}"})


def _transcribe(audio_bytes: bytes) -> str:
    from deepgram import DeepgramClient

    res = DeepgramClient(api_key=config.DEEPGRAM_API_KEY).listen.v1.media.transcribe_file(
        request=audio_bytes, model=config.DEEPGRAM_MODEL, smart_format=True, punctuate=True,
        language=config.DEEPGRAM_LANGUAGE,
    )
    return (res.results.channels[0].alternatives[0].transcript or "").strip()


@app.post("/api/voice")
async def handle_voice(audio: UploadFile = File(...), session_id: str = Form(...)):
    audio_bytes = await audio.read()
    if not audio_bytes:
        return JSONResponse(status_code=400, content={"error": "empty audio"})
    try:
        transcript = await asyncio.to_thread(_transcribe, audio_bytes)
    except Exception as e:  # noqa: BLE001
        log.exception("transcription failed")
        return JSONResponse(status_code=502, content={"error": f"Transcription failed: {e}"})
    if not transcript:
        return JSONResponse(status_code=400, content={"error": "no speech detected"})
    try:
        return await asyncio.to_thread(_reply, session_id, transcript)
    except Exception as e:  # noqa: BLE001
        log.exception("voice turn failed")
        return JSONResponse(status_code=502, content={"error": f"Assistant failed: {e}"})


# ---------------- telephony ----------------

def _stream_twiml(request_host: str | None, caller: str, resumed: bool = False,
                  say: str | None = None) -> Response:
    vr = VoiceResponse()
    if say:
        vr.say(say, voice="Polly.Aditi", language="hi-IN")
    stream = vr.connect().stream(url=security.public_base(request_host, "wss") + "/voice/stream")
    stream.parameter(name="caller", value=caller)
    if resumed:
        stream.parameter(name="resumed", value="1")
    return Response(content=str(vr), media_type="application/xml")


@app.api_route("/voice/incoming", methods=["GET", "POST"])
async def voice_incoming(request: Request):
    params = await security.verify_twilio_http(request)
    if params.get("AnsweredBy", "").startswith(("machine", "fax")):
        vr = VoiceResponse()
        vr.hangup()
        log.info("Outbound call reached %s, hanging up", params["AnsweredBy"])
        return Response(content=str(vr), media_type="application/xml")
    return _stream_twiml(request.headers.get("host"), phone.caller_from_webhook(params))


@app.api_route("/voice/fallback", methods=["GET", "POST"])
async def voice_fallback(request: Request, text: str, caller: str = ""):
    await security.verify_twilio_http(request)
    return _stream_twiml(request.headers.get("host"), caller, resumed=True, say=text)


@app.websocket("/voice/stream")
async def voice_stream(ws: WebSocket):
    await phone.handle_media_stream(ws)


@app.get("/api/voice/token", dependencies=[Depends(security.require_access_code)])
def voice_token():
    """Access token for the Twilio browser SDK. Needs TWILIO_API_KEY/SECRET and TWILIO_TWIML_APP_SID."""
    need = {"TWILIO_ACCOUNT_SID": config.TWILIO_ACCOUNT_SID, "TWILIO_API_KEY": config.TWILIO_API_KEY,
            "TWILIO_API_SECRET": config.TWILIO_API_SECRET, "TWILIO_TWIML_APP_SID": config.TWILIO_TWIML_APP_SID}
    missing = [k for k, v in need.items() if not v]
    if missing:
        return JSONResponse(status_code=503, content={"error": f"Not configured: {', '.join(missing)}"})
    from twilio.jwt.access_token import AccessToken
    from twilio.jwt.access_token.grants import VoiceGrant

    token = AccessToken(config.TWILIO_ACCOUNT_SID, config.TWILIO_API_KEY, config.TWILIO_API_SECRET,
                        identity="farmer_browser", ttl=900)
    token.add_grant(VoiceGrant(outgoing_application_sid=config.TWILIO_TWIML_APP_SID))
    jwt = token.to_jwt()
    return {"token": jwt.decode() if isinstance(jwt, bytes) else jwt, "identity": "farmer_browser"}


@app.post("/api/call/outbound", dependencies=[Depends(security.require_access_code)])
async def call_outbound(request: Request):
    """Have Twilio call a farmer and connect them to the assistant.

    Body (optional JSON): {"to": "+91..."}. The number must be in OUTBOUND_ALLOWED_NUMBERS;
    without a body the first allowed number is dialled.
    """
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 - empty or non-JSON body
        body = {}
    to = (body.get("to") if isinstance(body, dict) else None) or (
        config.OUTBOUND_ALLOWED_NUMBERS[0] if config.OUTBOUND_ALLOWED_NUMBERS else "")
    to = to.replace(" ", "").replace("-", "")
    if not to or to not in config.OUTBOUND_ALLOWED_NUMBERS:
        return JSONResponse(status_code=403, content={"error": "Number is not in OUTBOUND_ALLOWED_NUMBERS."})
    if not (config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and config.TWILIO_PHONE_NUMBER):
        return JSONResponse(status_code=503, content={"error": "Twilio is not configured."})

    from twilio.rest import Client

    url = security.public_base(request.headers.get("host")) + "/voice/incoming"

    def place():
        return Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN).calls.create(
            to=to, from_=config.TWILIO_PHONE_NUMBER, url=url, machine_detection="Enable",
            machine_detection_timeout=10)

    try:
        call = await asyncio.to_thread(place)
    except Exception as e:  # noqa: BLE001
        log.warning("outbound call failed: %s", e)
        return JSONResponse(status_code=502, content={"error": str(e)})
    log.info("Outbound call %s placed to ...%s", call.sid, to[-4:])
    return {"ok": True, "call_sid": call.sid}


@app.get("/api/call/{call_sid}/status", dependencies=[Depends(security.require_access_code)])
async def call_status(call_sid: str):
    if not (config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN):
        return JSONResponse(status_code=503, content={"error": "Twilio is not configured."})
    from twilio.rest import Client

    try:
        c = await asyncio.to_thread(
            lambda: Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN).calls(call_sid).fetch())
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=502, content={"error": str(e)})
    return {"sid": c.sid, "status": c.status, "duration": c.duration, "answered_by": c.answered_by}
