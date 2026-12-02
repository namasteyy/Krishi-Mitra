"""Request authentication: Twilio webhook signatures and the app access code."""

import hmac
import logging

from fastapi import HTTPException, Request
from twilio.request_validator import RequestValidator

from krishi import config

log = logging.getLogger("krishi.security")
_warned = False


def require_access_code(request: Request) -> None:
    """Protect endpoints that spend money (outbound calls, voice tokens).

    The caller must send header X-Access-Code matching APP_ACCESS_CODE. If APP_ACCESS_CODE is
    not set the endpoints are disabled entirely rather than left open.
    """
    if not config.APP_ACCESS_CODE:
        raise HTTPException(status_code=503, detail="APP_ACCESS_CODE is not configured on the server.")
    supplied = request.headers.get("x-access-code", "")
    if not hmac.compare_digest(supplied.encode(), config.APP_ACCESS_CODE.encode()):
        raise HTTPException(status_code=401, detail="Invalid access code.")


def public_base(request_host: str | None, scheme: str = "https") -> str:
    host = config.PUBLIC_HOST or (request_host or "")
    return f"{scheme}://{host}"


def _validation_active() -> bool:
    global _warned
    if not config.TWILIO_VALIDATE_SIGNATURE:
        return False
    if not config.TWILIO_AUTH_TOKEN:
        if not _warned:
            log.warning("TWILIO_AUTH_TOKEN not set: Twilio signature validation is OFF.")
            _warned = True
        return False
    return True


async def verify_twilio_http(request: Request) -> dict:
    """Validate X-Twilio-Signature on a webhook and return its form params."""
    params = {}
    if request.method == "POST":
        form = await request.form()
        params = {k: v for k, v in form.items() if isinstance(v, str)}
    if not _validation_active():
        return params

    signature = request.headers.get("x-twilio-signature", "")
    path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    url = public_base(request.headers.get("host")) + path
    if not RequestValidator(config.TWILIO_AUTH_TOKEN).validate(url, params, signature):
        log.warning("Rejected webhook with bad Twilio signature: %s", url)
        raise HTTPException(status_code=403, detail="Invalid Twilio signature.")
    return params


def verify_twilio_websocket(headers, path: str) -> bool:
    """Twilio signs the media-stream WebSocket handshake with the wss:// URL and no params."""
    if not _validation_active():
        return True
    signature = headers.get("x-twilio-signature", "")
    validator = RequestValidator(config.TWILIO_AUTH_TOKEN)
    for scheme in ("wss", "https"):
        if validator.validate(public_base(headers.get("host"), scheme) + path, {}, signature):
            return True
    log.warning("Rejected media stream with bad Twilio signature.")
    return False
