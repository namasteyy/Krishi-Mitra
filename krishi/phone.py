"""Real-time phone conversation over a Twilio bidirectional Media Stream.

Flow per call:
  Twilio audio (8 kHz mu-law) -> Deepgram streaming STT -> Gemini (streamed, with tools)
  -> sentence-by-sentence Silk TTS -> mu-law frames back to Twilio.

Playback tracking uses Twilio "mark" messages, so we know when the caller has actually
heard the reply. A caller who talks over the bot interrupts it ("clear" message).
"""
import asyncio
import base64
import contextlib
import json
import logging
import random
import re
import threading
import time
import urllib.parse

from fastapi import WebSocket, WebSocketDisconnect

from . import audio, config, profiles, security, tts
from .sessions import chats

log = logging.getLogger("krishi.phone")

FILLERS = [
    "Ek minute bhai, jaankari nikaal raha hoon.",
    "Thoda samay dijiye ji, abhi dekhta hoon.",
    "Bas ek moment, pata karta hoon.",
]
SILENCE_PROMPT = "Kya aap line par hain? Aur kuch poochna hai?"
ERROR_REPLY = "Maaf kijiye, abhi jawab dene mein dikkat aa rahi hai. Kripya dobara poochiye."
GOODBYE = "Dhanyavaad kisan bhai. Kabhi bhi dobara call kijiye. Namaste."

_filler_frames: list = []
active_calls: dict = {}  # stream_sid -> Call

_SENTENCE_END = re.compile(r"[.!?।॥\n]+[\"')\]]*\s")
MIN_SENTENCE_CHARS = 25


def split_sentences(buf: str) -> tuple[list, str]:
    """Pull complete sentences out of a streaming text buffer.

    Short sentences are merged with the next so TTS isn't called for two-word fragments.
    """
    out, start = [], 0
    for m in _SENTENCE_END.finditer(buf):
        piece = buf[start:m.end()].strip()
        if len(piece) >= MIN_SENTENCE_CHARS:
            out.append(piece)
            start = m.end()
    return out, buf[start:]


def caller_from_webhook(params: dict) -> str:
    """The farmer's phone number for this call (From on inbound, To on our outbound callback)."""
    direction = params.get("Direction", "")
    number = params.get("To", "") if direction.startswith("outbound") else params.get("From", "")
    return "" if number.startswith("client:") else number


async def prepare_fillers() -> None:
    """Pre-synthesise 'one moment' fillers so they can play instantly while tools run."""
    if not tts.enabled():
        log.info("TTS not configured; skipping filler pre-synthesis")
        return
    for text in FILLERS:
        wav = await asyncio.to_thread(tts.synthesize_wav, text)
        if wav:
            _filler_frames.append(audio.pcm_to_frames(audio.strip_wav_header(wav), config.SILK_SAMPLE_HZ))
    log.info("Cached %d filler clips", len(_filler_frames))


async def _hangup(call_sid: str) -> None:
    if not (call_sid and config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN):
        return
    from twilio.rest import Client

    def run():
        Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN).calls(call_sid).update(status="completed")

    try:
        await asyncio.to_thread(run)
    except Exception as e:  # noqa: BLE001
        log.warning("hangup failed for %s: %s", call_sid, e)


class Call:
    def __init__(self, ws: WebSocket, stream_sid: str, call_sid: str, caller: str, host: str):
        self.ws = ws
        self.stream_sid = stream_sid
        self.call_sid = call_sid
        self.caller = caller
        self.host = host
        self.chat = chats.get(call_sid, phone=caller, channel="phone")
        self.chat_thread_lock = threading.Lock()  # one Gemini request per chat at a time
        self.speak_lock = asyncio.Lock()

        self.dg = None
        self.dg_ctx = None
        self.dg_reconnects = 0

        self.buffer: list = []
        self.turn_id = 0
        self.turn_task: asyncio.Task | None = None
        self.tts_active = False
        self.pending_marks: set = set()
        self._mark_seq = 0
        self._speech_epoch = 0  # bumped on barge-in; any speech from an older epoch stops

        self.started = time.monotonic()
        self.last_activity = time.monotonic()
        self.prompted_silence = False
        self.turns = 0
        self.redirected = False
        self.closed = False
        self._tasks: set = set()

    # ---------- helpers ----------
    def spawn(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    @property
    def speaking(self) -> bool:
        return self.tts_active or bool(self.pending_marks)

    @property
    def busy(self) -> bool:
        return self.speaking or bool(self.turn_task and not self.turn_task.done())

    async def _send(self, msg: dict) -> None:
        if not self.closed:
            await self.ws.send_text(json.dumps(msg))

    async def send_frames(self, frames: list) -> None:
        for f in frames:
            await self._send({"event": "media", "streamSid": self.stream_sid,
                              "media": {"payload": base64.b64encode(f).decode()}})

    async def send_mark(self) -> None:
        self._mark_seq += 1
        name = f"m{self._mark_seq}"
        self.pending_marks.add(name)
        await self._send({"event": "mark", "streamSid": self.stream_sid, "mark": {"name": name}})

    def on_mark(self, name: str) -> None:
        self.pending_marks.discard(name)
        if not self.speaking:
            self.last_activity = time.monotonic()

    async def interrupt(self, reason: str) -> None:
        """Stop the bot talking because the caller started speaking."""
        if not self.speaking:
            return
        log.info("[%s] barge-in: %s", self.call_sid[:8], reason)
        self._speech_epoch += 1
        if self.turn_task and not self.turn_task.done():
            self.turn_task.cancel()
        self.pending_marks.clear()
        self.tts_active = False
        await self._send({"event": "clear", "streamSid": self.stream_sid})

    # ---------- speaking ----------
    async def speak(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        epoch = self._speech_epoch
        async with self.speak_lock:
            if epoch != self._speech_epoch or self.closed:
                return
            self.tts_active = True
            sent_any = False
            try:
                if not tts.enabled():
                    raise RuntimeError("TTS not configured")
                enc = audio.UlawEncoder(config.SILK_SAMPLE_HZ)
                async with contextlib.aclosing(tts.stream_pcm(text)) as stream:
                    async for pcm in stream:
                        if epoch != self._speech_epoch:
                            return
                        frames = enc.feed(pcm)
                        if frames:
                            await self.send_frames(frames)
                            sent_any = True
                await self.send_frames(enc.flush())
                await self.send_mark()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("[%s] TTS failed (%s)", self.call_sid[:8], e)
                if not sent_any:
                    await self.polly_fallback(text)
            finally:
                self.tts_active = False

    async def polly_fallback(self, text: str) -> None:
        """Hand the call to Twilio's own Hindi voice for this reply, then reconnect the stream."""
        if not (config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and self.call_sid):
            return
        from twilio.rest import Client

        url = (security.public_base(self.host) + "/voice/fallback?" +
               urllib.parse.urlencode({"text": text[:500], "caller": self.caller}))

        def run():
            Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN).calls(self.call_sid).update(url=url)

        try:
            await asyncio.to_thread(run)
            self.redirected = True
            log.info("[%s] redirected to Polly fallback", self.call_sid[:8])
        except Exception as e:  # noqa: BLE001
            log.warning("[%s] Polly fallback failed: %s", self.call_sid[:8], e)

    async def play_filler(self) -> None:
        if _filler_frames and not self.speaking:
            await self.send_frames(random.choice(_filler_frames))
            await self.send_mark()

    # ---------- conversation ----------
    def on_utterance(self, text: str) -> None:
        self.turns += 1
        self.turn_id += 1
        self.prompted_silence = False
        self.last_activity = time.monotonic()
        log.info("[%s] farmer: %s", self.call_sid[:8], text)
        if self.turn_task and not self.turn_task.done():
            self.turn_task.cancel()  # newer speech supersedes a reply still being prepared
        self.turn_task = self.spawn(self.respond(text, self.turn_id))

    async def respond(self, utterance: str, turn_id: int) -> None:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()

        def generate():
            try:
                with self.chat_thread_lock:
                    for chunk in self.chat.send_message_stream(utterance):
                        try:
                            piece = chunk.text
                        except Exception:  # noqa: BLE001 - chunks holding only tool calls
                            piece = None
                        if piece:
                            loop.call_soon_threadsafe(queue.put_nowait, piece)
            except Exception as e:  # noqa: BLE001
                loop.call_soon_threadsafe(queue.put_nowait, e)
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)

        producer = asyncio.ensure_future(asyncio.to_thread(generate))
        filler = self.spawn(self._filler_after_delay())
        buf, reply = "", []
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                if isinstance(item, Exception):
                    log.warning("[%s] Gemini error: %s", self.call_sid[:8], item)
                    filler.cancel()
                    await self.speak(ERROR_REPLY)
                    return
                buf += item
                sentences, buf = split_sentences(buf)
                for s in sentences:
                    if turn_id != self.turn_id:
                        return
                    filler.cancel()
                    reply.append(s)
                    await self.speak(s)
            if buf.strip() and turn_id == self.turn_id:
                filler.cancel()
                reply.append(buf.strip())
                await self.speak(buf.strip())
            log.info("[%s] bot: %s", self.call_sid[:8], " ".join(reply))
        finally:
            filler.cancel()
            # Let the Gemini thread finish in the background; its result lands in chat history.

    async def _filler_after_delay(self) -> None:
        try:
            await asyncio.sleep(config.THINKING_FILLER_DELAY)
            await self.play_filler()
        except asyncio.CancelledError:
            pass

    async def greet(self) -> None:
        p = profiles.get(self.caller) if self.caller else {}
        if p.get("district"):
            name = f" {p['name']} ji" if p.get("name") else ""
            text = (f"Namaste{name}, Kisan Sahayak mein phir se swagat hai. "
                    f"Aaj {p['district']} ke liye mandi bhav, mausam, fasal ya yojana, kya jaankari chahiye?")
        else:
            text = ("Namaste, main Kisan Sahayak hoon. Mandi bhav, mausam, fasal ki bimari aur sarkari "
                    "yojana ke baare mein apni bhasha mein poochiye. Aap kis zile se bol rahe hain?")
        await self.speak(text)

    # ---------- speech-to-text ----------
    async def connect_stt(self) -> None:
        from deepgram import AsyncDeepgramClient

        dg = AsyncDeepgramClient(api_key=config.DEEPGRAM_API_KEY)
        self.dg_ctx = dg.listen.v1.connect(
            model=config.DEEPGRAM_MODEL,
            language=config.DEEPGRAM_LANGUAGE,
            encoding="mulaw",
            sample_rate=8000,
            channels=1,
            smart_format=True,
            interim_results=True,
            utterance_end_ms=1000,
            vad_events=True,
            endpointing=300,
        )
        self.dg = await self.dg_ctx.__aenter__()
        self.spawn(self._stt_loop(self.dg))

    async def _stt_loop(self, conn) -> None:
        try:
            async for msg in conn:
                if isinstance(msg, (bytes, bytearray)):
                    continue
                await self.on_stt_message(msg)
        except asyncio.CancelledError:
            return
        except Exception as e:  # noqa: BLE001
            log.warning("[%s] Deepgram stream error: %s", self.call_sid[:8], e)
        if self.closed or conn is not self.dg:
            return
        if self.dg_reconnects < 2:
            self.dg_reconnects += 1
            log.info("[%s] reconnecting Deepgram (attempt %d)", self.call_sid[:8], self.dg_reconnects)
            try:
                await self.close_stt()
                await self.connect_stt()
                return
            except Exception as e:  # noqa: BLE001
                log.warning("[%s] Deepgram reconnect failed: %s", self.call_sid[:8], e)
        await self.speak(ERROR_REPLY)
        await self.end_call()

    async def on_stt_message(self, msg) -> None:
        d = msg if isinstance(msg, dict) else (msg.model_dump() if hasattr(msg, "model_dump") else {})
        kind = d.get("type")
        if kind == "UtteranceEnd":
            self._flush()
            return
        if kind != "Results":
            return
        alts = (d.get("channel") or {}).get("alternatives") or []
        text = (alts[0].get("transcript") if alts else "") or ""
        text = text.strip()
        if not text:
            return
        self.last_activity = time.monotonic()
        if (config.BARGE_IN_ENABLED and self.speaking
                and len(text.split()) >= config.BARGE_IN_MIN_WORDS):
            await self.interrupt(text)
        if d.get("is_final"):
            self.buffer.append(text)
            if d.get("speech_final"):
                self._flush()

    def _flush(self) -> None:
        utterance = " ".join(self.buffer).strip()
        self.buffer = []
        if utterance:
            self.on_utterance(utterance)

    async def close_stt(self) -> None:
        dg, ctx = self.dg, self.dg_ctx
        self.dg, self.dg_ctx = None, None
        if dg:
            try:
                await dg.send_close_stream()
            except Exception:  # noqa: BLE001
                pass
        if ctx:
            try:
                await ctx.__aexit__(None, None, None)
            except Exception:  # noqa: BLE001
                pass

    async def on_audio(self, payload: str) -> None:
        if self.dg:
            try:
                await self.dg.send_media(base64.b64decode(payload))
            except Exception:  # noqa: BLE001 - reconnect logic in _stt_loop handles a dead socket
                pass

    # ---------- lifecycle ----------
    async def watchdog(self) -> None:
        while not self.closed:
            await asyncio.sleep(1)
            if self.busy:
                continue
            idle = time.monotonic() - self.last_activity
            if idle >= config.SILENCE_HANGUP_SECONDS:
                log.info("[%s] silent for %ds, ending call", self.call_sid[:8], int(idle))
                await self.speak(GOODBYE)
                await asyncio.sleep(6)  # let the goodbye play
                await self.end_call()
                return
            if idle >= config.SILENCE_PROMPT_SECONDS and not self.prompted_silence:
                self.prompted_silence = True
                await self.speak(SILENCE_PROMPT)

    async def end_call(self) -> None:
        await _hangup(self.call_sid)
        try:
            await self.ws.close()
        except Exception:  # noqa: BLE001
            pass

    async def cleanup(self) -> None:
        self.closed = True
        for t in list(self._tasks):
            t.cancel()
        await self.close_stt()
        if not self.redirected:
            chats.drop(self.call_sid)
        log.info("[%s] call ended: %.0fs, %d turns, caller=%s", self.call_sid[:8],
                 time.monotonic() - self.started, self.turns, _mask(self.caller))


def _mask(phone: str) -> str:
    return f"...{phone[-4:]}" if phone else "unknown"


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
                call = Call(ws, data.get("streamSid") or start.get("streamSid", ""),
                            start.get("callSid", ""), params.get("caller", ""), ws.headers.get("host", ""))
                active_calls[call.stream_sid] = call
                resumed = params.get("resumed") == "1"
                if call.caller and not resumed:
                    profiles.record_call(call.caller)
                log.info("[%s] stream started caller=%s", call.call_sid[:8], _mask(call.caller))
                try:
                    await call.connect_stt()
                except Exception as e:  # noqa: BLE001
                    log.error("[%s] could not start speech recognition: %s", call.call_sid[:8], e)
                    await call.speak(ERROR_REPLY)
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
    except Exception:  # noqa: BLE001
        log.exception("media stream error")
    finally:
        if call:
            active_calls.pop(call.stream_sid, None)
            await call.cleanup()
