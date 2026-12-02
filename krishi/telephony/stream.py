"""Twilio bidirectional Media Stream endpoint: one WebSocket per call leg."""

import json
import logging

from fastapi import WebSocket, WebSocketDisconnect

from krishi import security
from krishi.storage import profiles
from krishi.telephony.call import Call, mask

log = logging.getLogger("krishi.stream")

active_calls: dict[str, Call] = {}  # stream_sid -> Call


def caller_from_webhook(params: dict) -> str:
    """The farmer's phone number for this call (From on inbound, To on our outbound callback)."""
    direction = params.get("Direction", "")
    number = params.get("To", "") if direction.startswith("outbound") else params.get("From", "")
    return "" if number.startswith("client:") else number


async def handle_media_stream(ws: WebSocket) -> None:
    if not security.verify_twilio_websocket(ws.headers, ws.url.path):
        await ws.close(code=1008)
        return
    await ws.accept()
    call: Call | None = None
    try:
        while True:
            data = json.loads(await ws.receive_text())
            event = data.get("event")
            if event == "start":
                start = data.get("start", {})
                params = start.get("customParameters", {}) or {}
                call = Call(
                    ws,
                    data.get("streamSid") or start.get("streamSid", ""),
                    start.get("callSid", ""),
                    params.get("caller", ""),
                    ws.headers.get("host", ""),
                )
                active_calls[call.stream_sid] = call
                resumed = params.get("resumed") == "1"
                if call.caller and not resumed:
                    profiles.record_call(call.caller)
                log.info("[%s] stream started caller=%s", call.call_sid[:8], mask(call.caller))
                try:
                    await call.connect_stt()
                except Exception as e:  # noqa: BLE001
                    log.error("[%s] could not start speech recognition: %s", call.call_sid[:8], e)
                    await call.speak(call.phrase("error"))
                    await call.end_call()
                    break
                call.spawn(call.watchdog())
                if not resumed:
                    call.spawn(call.greet())
            elif event == "media" and call:
                await call.on_audio(data.get("media", {}).get("payload", ""))
            elif event == "mark" and call:
                call.on_mark(data.get("mark", {}).get("name", ""))
            elif event == "stop":
                break
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("media stream error")
    finally:
        if call:
            active_calls.pop(call.stream_sid, None)
            await call.cleanup()
