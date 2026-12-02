"""Streaming speech-to-text providers for phone audio (8 kHz mu-law from Twilio).

Each provider calls back into a listener (the Call) with:
    await listener.stt_interim(text)                 partial words while the caller is talking
    await listener.stt_final(text, lang, end)        a finished segment; end=True closes the utterance
    await listener.stt_utterance_end()               caller stopped talking (flush what you have)
    await listener.stt_closed(error)                 connection ended unexpectedly

Providers (config.STT_PROVIDER):
  azure:    Microsoft Azure AI Speech, continuous language detection across AZURE_LANGUAGES.
  deepgram: Deepgram nova-3 "multi" (Hindi + English).
"""
import asyncio
import logging

import audioop

from . import config

log = logging.getLogger("krishi.stt")


def create(listener):
    if config.STT_PROVIDER == "azure":
        return AzureSTT(listener)
    return DeepgramSTT(listener)


class DeepgramSTT:
    def __init__(self, listener):
        self.listener = listener
        self._conn = None
        self._ctx = None
        self._task = None
        self._closing = False

    async def start(self) -> None:
        from deepgram import AsyncDeepgramClient

        dg = AsyncDeepgramClient(api_key=config.DEEPGRAM_API_KEY)
        self._ctx = dg.listen.v1.connect(
            model=config.DEEPGRAM_MODEL, language=config.DEEPGRAM_LANGUAGE, encoding="mulaw",
            sample_rate=8000, channels=1, smart_format=True, interim_results=True,
            utterance_end_ms=1000, vad_events=True, endpointing=300,
        )
        self._conn = await self._ctx.__aenter__()
        self._task = asyncio.create_task(self._loop())

    async def _loop(self) -> None:
        error = None
        try:
            async for msg in self._conn:
                if not isinstance(msg, (bytes, bytearray)):
                    await self.handle(msg)
        except asyncio.CancelledError:
            return
        except Exception as e:  # noqa: BLE001
            error = str(e)
        if not self._closing:
            await self.listener.stt_closed(error or "Deepgram connection closed")

    async def handle(self, msg) -> None:
        d = msg if isinstance(msg, dict) else (msg.model_dump() if hasattr(msg, "model_dump") else {})
        kind = d.get("type")
        if kind == "UtteranceEnd":
            await self.listener.stt_utterance_end()
            return
        if kind != "Results":
            return
        alts = (d.get("channel") or {}).get("alternatives") or []
        alt = alts[0] if alts else {}
        text = (alt.get("transcript") or "").strip()
        if not text:
            return
        if not d.get("is_final"):
            await self.listener.stt_interim(text)
            return
        langs = alt.get("languages") or []
        await self.listener.stt_final(text, langs[0] if langs else "", bool(d.get("speech_final")))

    async def send(self, mulaw: bytes) -> None:
        if self._conn:
            try:
                await self._conn.send_media(mulaw)
            except Exception:  # noqa: BLE001 - _loop reports the dead socket
                pass

    async def close(self) -> None:
        self._closing = True
        if self._task:
            self._task.cancel()
        if self._conn:
            try:
                await self._conn.send_close_stream()
            except Exception:  # noqa: BLE001
                pass
        if self._ctx:
            try:
                await self._ctx.__aexit__(None, None, None)
            except Exception:  # noqa: BLE001
                pass
        self._conn = self._ctx = None


class AzureSTT:
    """Azure continuous recognition fed by a push stream. SDK callbacks arrive on SDK threads
    and are handed to the asyncio loop."""

    def __init__(self, listener):
        self.listener = listener
        self._loop = None
        self._push = None
        self._recognizer = None
        self._closing = False

    def _emit(self, coro_fn, *args) -> None:
        if self._loop and not self._closing:
            asyncio.run_coroutine_threadsafe(coro_fn(*args), self._loop)

    async def start(self) -> None:
        import azure.cognitiveservices.speech as speechsdk

        self._loop = asyncio.get_running_loop()
        cfg = speechsdk.SpeechConfig(subscription=config.AZURE_SPEECH_KEY, region=config.AZURE_SPEECH_REGION)
        cfg.set_property(speechsdk.PropertyId.SpeechServiceConnection_LanguageIdMode, "Continuous")
        cfg.set_property(speechsdk.PropertyId.Speech_SegmentationSilenceTimeoutMs, str(config.AZURE_SILENCE_MS))
        fmt = speechsdk.audio.AudioStreamFormat(samples_per_second=8000, bits_per_sample=16, channels=1)
        self._push = speechsdk.audio.PushAudioInputStream(fmt)
        audio_cfg = speechsdk.audio.AudioConfig(stream=self._push)
        langs = config.AZURE_LANGUAGES or ["hi-IN"]
        kwargs = {}
        if len(langs) > 1:
            kwargs["auto_detect_source_language_config"] = \
                speechsdk.languageconfig.AutoDetectSourceLanguageConfig(languages=langs)
        else:
            kwargs["language"] = langs[0]
        rec = speechsdk.SpeechRecognizer(speech_config=cfg, audio_config=audio_cfg, **kwargs)

        def recognizing(evt):
            text = (evt.result.text or "").strip()
            if text:
                self._emit(self.listener.stt_interim, text)

        def recognized(evt):
            if evt.result.reason != speechsdk.ResultReason.RecognizedSpeech:
                return
            text = (evt.result.text or "").strip()
            if not text:
                return
            lang = ""
            if len(langs) > 1:
                try:
                    lang = speechsdk.AutoDetectSourceLanguageResult(evt.result).language or ""
                except Exception:  # noqa: BLE001
                    lang = ""
            else:
                lang = langs[0]
            # Azure ends a segment after AZURE_SILENCE_MS of silence: treat it as a full utterance.
            self._emit(self.listener.stt_final, text, lang, True)

        def canceled(evt):
            details = getattr(evt, "error_details", "") or ""
            if not details:
                try:
                    details = evt.cancellation_details.error_details or str(evt.cancellation_details.reason)
                except Exception:  # noqa: BLE001
                    details = str(getattr(evt, "reason", ""))
            log.warning("Azure STT canceled: %s", details)
            self._emit(self.listener.stt_closed, details or "Azure STT canceled")

        rec.recognizing.connect(recognizing)
        rec.recognized.connect(recognized)
        rec.canceled.connect(canceled)
        self._recognizer = rec
        await asyncio.to_thread(lambda: rec.start_continuous_recognition_async().get())

    async def send(self, mulaw: bytes) -> None:
        if self._push and not self._closing:
            self._push.write(audioop.ulaw2lin(mulaw, 2))

    async def close(self) -> None:
        self._closing = True
        if self._push:
            try:
                self._push.close()
            except Exception:  # noqa: BLE001
                pass
        rec, self._recognizer = self._recognizer, None
        if rec:
            try:
                await asyncio.wait_for(
                    asyncio.to_thread(lambda: rec.stop_continuous_recognition_async().get()), timeout=5)
            except Exception:  # noqa: BLE001
                pass
