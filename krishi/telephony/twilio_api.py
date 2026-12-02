"""Thin wrappers around the Twilio REST API and TwiML.

Blocking SDK calls are run in a worker thread so the event loop (and live calls) never stall.
"""

import asyncio
import logging

from twilio.twiml.voice_response import VoiceResponse

from krishi import config

log = logging.getLogger("krishi.twilio")


def configured() -> bool:
    return bool(config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN)


def _client():
    from twilio.rest import Client

    return Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)


async def hangup(call_sid: str) -> None:
    if not (call_sid and configured()):
        return
    try:
        await asyncio.to_thread(lambda: _client().calls(call_sid).update(status="completed"))
    except Exception as e:  # noqa: BLE001
        log.warning("hangup failed for %s: %s", call_sid, e)


async def redirect(call_sid: str, url: str) -> bool:
    """Point a live call at new TwiML (used for the Polly voice fallback)."""
    if not (call_sid and configured()):
        return False
    try:
        await asyncio.to_thread(lambda: _client().calls(call_sid).update(url=url))
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("redirect failed for %s: %s", call_sid, e)
        return False


async def place_call(to: str, twiml_url: str):
    """Outbound call with answering-machine detection (AnsweredBy arrives on the webhook)."""
    return await asyncio.to_thread(
        lambda: _client().calls.create(
            to=to,
            from_=config.TWILIO_PHONE_NUMBER,
            url=twiml_url,
            machine_detection="Enable",
            machine_detection_timeout=10,
        )
    )


async def fetch_call(call_sid: str):
    return await asyncio.to_thread(lambda: _client().calls(call_sid).fetch())


def voice_token(identity: str = "farmer_browser", ttl: int = 900) -> str:
    from twilio.jwt.access_token import AccessToken
    from twilio.jwt.access_token.grants import VoiceGrant

    token = AccessToken(
        config.TWILIO_ACCOUNT_SID, config.TWILIO_API_KEY, config.TWILIO_API_SECRET, identity=identity, ttl=ttl
    )
    token.add_grant(VoiceGrant(outgoing_application_sid=config.TWILIO_TWIML_APP_SID))
    jwt = token.to_jwt()
    return jwt.decode() if isinstance(jwt, bytes) else jwt


def stream_twiml(wss_url: str, caller: str, *, resumed: bool = False, say: str | None = None) -> str:
    """TwiML that (optionally) speaks with Polly, then connects a bidirectional media stream."""
    vr = VoiceResponse()
    if say:
        vr.say(say, voice="Polly.Aditi", language="hi-IN")
    stream = vr.connect().stream(url=wss_url)
    stream.parameter(name="caller", value=caller)
    if resumed:
        stream.parameter(name="resumed", value="1")
    return str(vr)


def hangup_twiml() -> str:
    vr = VoiceResponse()
    vr.hangup()
    return str(vr)
