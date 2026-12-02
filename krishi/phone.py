"""Real-time phone conversation over a Twilio bidirectional Media Stream.

Flow per call:
  Twilio audio (8 kHz mu-law) -> streaming STT (Azure or Deepgram, see stt.py)
  -> Gemini (streamed, with tools) -> sentence-by-sentence TTS in the caller's language
  -> mu-law frames back to Twilio.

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

from . import audio, config, phrases, profiles, security, stt, tts
from .sessions import chats

log = logging.getLogger("krishi.phone")

_filler_frames: dict = {}  # language code -> list of pre-encoded filler clips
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


async def filler_clips(lang: str) -> list:
    """'One moment' clips for a language, synthesised once and cached."""
    code = phrases.base(lang) if config.TTS_SCRIPT != "roman" else "hi-roman"
    if code in _filler_frames or not tts.enabled():
        return _filler_frames.get(code, [])
    clips = []
    for text in phrases.get("fillers", lang):
        wav = await asyncio.to_thread(tts.synthesize_wav, text, lang)
        if wav:
            clips.append(audio.pcm_to_frames(audio.strip_wav_header(wav), tts.sample_rate()))
    _filler_frames[code] = clips
    return clips


async def prepare_fillers() -> None:
    """Pre-synthesise Hindi fillers at startup; other languages are cached on first use."""
    if not tts.enabled():
        log.info("TTS not configured; skipping filler pre-synthesis")
        return
    clips = await filler_clips("hi")
    log.info("Cached %d filler clips (tts=%s, stt=%s)", len(clips), config.TTS_PROVIDER, config.STT_PROVIDER)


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

        self.stt = None
        self.stt_restarts = 0
        self.lang = ""  # detected language of the caller, e.g. "mr-IN"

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
                enc = audio.UlawEncoder(tts.sample_rate())
                async with contextlib.aclosing(tts.stream_pcm(text, self.lang or "hi")) as stream:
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
        clips = await filler_clips(self.lang or "hi")
        if clips and not self.speaking:
            await self.send_frames(random.choice(clips))
            await self.send_mark()

    def phrase(self, key: str) -> str:
        return phrases.get(key, self.lang or "hi")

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
                    await self.speak(self.phrase("error"))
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
        if p.get("language") and not self.lang:
            self.lang = p["language"]
        if p.get("district"):
            name = f" {p['name']} ji" if p.get("name") else ""
            text = self.phrase("greet_back").format(name=name, district=p["district"])
        else:
            text = self.phrase("greet_new")
        await self.speak(text)

    # ---------- speech-to-text ----------
    async def connect_stt(self) -> None:
        self.stt = stt.create(self)
        await self.stt.start()

    async def close_stt(self) -> None:
        provider, self.stt = self.stt, None
        if provider:
            await provider.close()

    async def stt_interim(self, text: str) -> None:
        self.last_activity = time.monotonic()
        await self._maybe_barge_in(text)

    async def stt_final(self, text: str, lang: str, end: bool) -> None:
        self.last_activity = time.monotonic()
        await self._maybe_barge_in(text)
        if lang:
            self._set_language(lang)
        self.buffer.append(text)
        if end:
            self._flush()

    async def stt_utterance_end(self) -> None:
        self._flush()

    async def stt_closed(self, error: str | None) -> None:
        if self.closed:
            return
        log.warning("[%s] speech recognition stopped: %s", self.call_sid[:8], error)
        await self.close_stt()
        if self.stt_restarts < 2:
            self.stt_restarts += 1
            try:
                await self.connect_stt()
                log.info("[%s] speech recognition restarted", self.call_sid[:8])
                return
            except Exception as e:  # noqa: BLE001
                log.warning("[%s] restart failed: %s", self.call_sid[:8], e)
        await self.speak(self.phrase("error"))
        await self.end_call()

    async def _maybe_barge_in(self, text: str) -> None:
        if (config.BARGE_IN_ENABLED and self.speaking
                and len(text.split()) >= config.BARGE_IN_MIN_WORDS):
            await self.interrupt(text)

    def _set_language(self, lang: str) -> None:
        if phrases.base(lang) == phrases.base(self.lang) and self.lang:
            return
        self.lang = lang
        log.info("[%s] caller language: %s", self.call_sid[:8], lang)
        if self.caller:
            profiles.save(self.caller, language=lang)

    def _flush(self) -> None:
        utterance = " ".join(self.buffer).strip()
        self.buffer = []
        if not utterance:
            return
        if self.lang and config.STT_PROVIDER == "azure":
            # Scripts are shared (Hindi/Marathi both use Devanagari), so tell Gemini explicitly.
            name = phrases.LANGUAGE_NAMES.get(phrases.base(self.lang), self.lang)
            utterance = f"[Caller is speaking {name}] {utterance}"
        self.on_utterance(utterance)

    async def on_audio(self, payload: str) -> None:
        if self.stt and payload:
            await self.stt.send(base64.b64decode(payload))

    # ---------- lifecycle ----------
    async def watchdog(self) -> None:
        while not self.closed:
            await asyncio.sleep(1)
            if self.busy:
                continue
            idle = time.monotonic() - self.last_activity
            if idle >= config.SILENCE_HANGUP_SECONDS:
                log.info("[%s] silent for %ds, ending call", self.call_sid[:8], int(idle))
                await self.speak(self.phrase("goodbye"))
                await asyncio.sleep(6)  # let the goodbye play
                await self.end_call()
                return
            if idle >= config.SILENCE_PROMPT_SECONDS and not self.prompted_silence:
                self.prompted_silence = True
                await self.speak(self.phrase("silence"))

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
    except Exception:  # noqa: BLE001
        log.exception("media stream error")
    finally:
        if call:
            active_calls.pop(call.stream_sid, None)
            await call.cleanup()
