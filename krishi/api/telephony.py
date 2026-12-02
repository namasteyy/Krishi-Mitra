"""Twilio-facing routes (webhooks + media stream) and the protected call-control API."""

import logging

from fastapi import APIRouter, Depends, Request, WebSocket
from fastapi.responses import JSONResponse, Response

from krishi import config, security
from krishi.telephony import stream, twilio_api

log = logging.getLogger("krishi.api.telephony")
router = APIRouter()
protected = [Depends(security.require_access_code)]


def _xml(body: str) -> Response:
    return Response(content=body, media_type="application/xml")


def _stream_url(request: Request) -> str:
    return security.public_base(request.headers.get("host"), "wss") + "/voice/stream"


# ---- Twilio webhooks (signature-checked) ----


@router.api_route("/voice/incoming", methods=["GET", "POST"], tags=["twilio"])
async def voice_incoming(request: Request):
    """Answer a call (inbound, or our outbound callback) and connect the media stream."""
    params = await security.verify_twilio_http(request)
    if params.get("AnsweredBy", "").startswith(("machine", "fax")):
        log.info("Outbound call reached %s, hanging up", params["AnsweredBy"])
        return _xml(twilio_api.hangup_twiml())
    return _xml(twilio_api.stream_twiml(_stream_url(request), stream.caller_from_webhook(params)))


@router.api_route("/voice/fallback", methods=["GET", "POST"], tags=["twilio"])
async def voice_fallback(request: Request, text: str, caller: str = ""):
    """Speak one reply with Twilio's Polly voice (TTS outage), then reconnect the stream."""
    await security.verify_twilio_http(request)
    return _xml(twilio_api.stream_twiml(_stream_url(request), caller, resumed=True, say=text))


@router.websocket("/voice/stream")
async def voice_stream(ws: WebSocket):
    await stream.handle_media_stream(ws)


# ---- Call control (requires X-Access-Code) ----


@router.post("/api/call/outbound", dependencies=protected, tags=["calls"])
async def call_outbound(request: Request):
    """Have Twilio call a farmer and connect them to the assistant.

    Body (optional JSON): `{"to": "+91..."}`. The number must be in OUTBOUND_ALLOWED_NUMBERS;
    without a body the first allowed number is dialled.
    """
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 - empty or non-JSON body
        body = {}
    default = config.OUTBOUND_ALLOWED_NUMBERS[0] if config.OUTBOUND_ALLOWED_NUMBERS else ""
    to = ((body.get("to") if isinstance(body, dict) else None) or default).replace(" ", "").replace("-", "")
    if not to or to not in config.OUTBOUND_ALLOWED_NUMBERS:
        return JSONResponse(status_code=403, content={"error": "Number is not in OUTBOUND_ALLOWED_NUMBERS."})
    if not (twilio_api.configured() and config.TWILIO_PHONE_NUMBER):
        return JSONResponse(status_code=503, content={"error": "Twilio is not configured."})
    try:
        call = await twilio_api.place_call(
            to, security.public_base(request.headers.get("host")) + "/voice/incoming"
        )
    except Exception as e:  # noqa: BLE001
        log.warning("outbound call failed: %s", e)
        return JSONResponse(status_code=502, content={"error": str(e)})
    log.info("Outbound call %s placed to ...%s", call.sid, to[-4:])
    return {"ok": True, "call_sid": call.sid}


@router.get("/api/call/{call_sid}/status", dependencies=protected, tags=["calls"])
async def call_status(call_sid: str):
    if not twilio_api.configured():
        return JSONResponse(status_code=503, content={"error": "Twilio is not configured."})
    try:
        c = await twilio_api.fetch_call(call_sid)
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=502, content={"error": str(e)})
    return {"sid": c.sid, "status": c.status, "duration": c.duration, "answered_by": c.answered_by}


@router.get("/api/voice/token", dependencies=protected, tags=["calls"])
def voice_token():
    """Access token for the Twilio browser SDK. Needs TWILIO_API_KEY/SECRET and TWILIO_TWIML_APP_SID."""
    need = {
        "TWILIO_ACCOUNT_SID": config.TWILIO_ACCOUNT_SID,
        "TWILIO_API_KEY": config.TWILIO_API_KEY,
        "TWILIO_API_SECRET": config.TWILIO_API_SECRET,
        "TWILIO_TWIML_APP_SID": config.TWILIO_TWIML_APP_SID,
    }
    missing = [k for k, v in need.items() if not v]
    if missing:
        return JSONResponse(status_code=503, content={"error": f"Not configured: {', '.join(missing)}"})
    return {"token": twilio_api.voice_token(), "identity": "farmer_browser"}
