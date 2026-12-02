"""Text-to-speech, streaming (phone) and one-shot (web).

Providers (config.TTS_PROVIDER):
  azure: Microsoft Azure neural voices, one per Indian language, reads native scripts.
  silk:  Silk API, single Hindi voice that reads Roman-script Hindi.
"""

import asyncio
import logging
import re
from xml.sax.saxutils import escape

import requests

from krishi import config
from krishi.agent import llm
from krishi.speech import audio, phrases

log = logging.getLogger("krishi.tts")

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_MARKDOWN = re.compile(r"[*#_`>~]+")

# Default Azure neural voice per language (override with AZURE_VOICES). Check names in the
# Azure voice gallery if you change regions: availability can differ.
AZURE_DEFAULT_VOICES = {
    "hi": "hi-IN-SwaraNeural",
    "en": "en-IN-NeerjaNeural",
    "mr": "mr-IN-AarohiNeural",
    "gu": "gu-IN-DhwaniNeural",
    "pa": "pa-IN-VaaniNeural",
    "bn": "bn-IN-TanishaaNeural",
    "ta": "ta-IN-PallaviNeural",
    "te": "te-IN-ShrutiNeural",
    "kn": "kn-IN-SapnaNeural",
    "ml": "ml-IN-SobhanaNeural",
    "or": "or-IN-SubhasiniNeural",
    "ur": "ur-IN-GulNeural",
}
AZURE_LOCALES = {
    "hi": "hi-IN",
    "en": "en-IN",
    "mr": "mr-IN",
    "gu": "gu-IN",
    "pa": "pa-IN",
    "bn": "bn-IN",
    "ta": "ta-IN",
    "te": "te-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "or": "or-IN",
    "ur": "ur-IN",
}
AZURE_RATE = 16000  # raw-16khz-16bit-mono-pcm


def enabled() -> bool:
    if config.TTS_PROVIDER == "azure":
        return bool(config.AZURE_SPEECH_KEY)
    return bool(config.SILK_ENDPOINT and config.SILK_API_KEY)


def sample_rate() -> int:
    return AZURE_RATE if config.TTS_PROVIDER == "azure" else config.SILK_SAMPLE_HZ


def clean_for_speech(text: str) -> str:
    return re.sub(r"\s+", " ", _MARKDOWN.sub(" ", text or "")).strip()


def to_roman(text: str) -> str:
    """Transliterate Devanagari to Roman Hinglish. Only a fallback: the system prompt already asks
    the model to answer in Roman script, so this extra LLM round-trip is normally skipped."""
    if not _DEVANAGARI.search(text):
        return text
    prompt = (
        "Transliterate this Hindi text into natural Roman-script Hinglish exactly as it is pronounced. "
        "Keep English words and numbers as they are. Do not translate. Return only the text.\n\n" + text
    )
    try:
        resp = llm.client().models.generate_content(model=config.GEMINI_MODEL, contents=prompt)
        return (resp.text or text).strip()
    except Exception as e:  # noqa: BLE001
        log.warning("transliteration failed: %s", e)
        return text


def prepare(text: str) -> str:
    text = clean_for_speech(text)
    if config.TTS_SCRIPT == "roman":
        text = to_roman(text)
    return text


# ---------- request builders ----------


def azure_voice(lang: str) -> tuple[str, str]:
    code = phrases.base(lang)
    locale = AZURE_LOCALES.get(code, "hi-IN")
    voice = config.AZURE_VOICES.get(locale) or AZURE_DEFAULT_VOICES.get(code) or AZURE_DEFAULT_VOICES["hi"]
    return locale, voice


def azure_ssml(text: str, lang: str) -> str:
    locale, voice = azure_voice(lang)
    return (
        f"<speak version='1.0' xml:lang='{locale}'><voice name='{voice}'>"
        f"<prosody rate='-8%'>{escape(text)}</prosody></voice></speak>"
    )


def _request(text: str, lang: str, *, raw: bool, stream: bool) -> requests.Response:
    if config.TTS_PROVIDER == "azure":
        url = f"https://{config.AZURE_SPEECH_REGION}.tts.speech.microsoft.com/cognitiveservices/v1"
        headers = {
            "Ocp-Apim-Subscription-Key": config.AZURE_SPEECH_KEY,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "raw-16khz-16bit-mono-pcm" if raw else "riff-16khz-16bit-mono-pcm",
            "User-Agent": "krishi-mitra",
        }
        return requests.post(
            url, data=azure_ssml(text, lang).encode("utf-8"), headers=headers, stream=stream, timeout=15
        )
    payload = {
        "text": text,
        "model": config.SILK_VOICE_ID,
        "voice_id": config.SILK_VOICE_ID,
        "format": "pcm_s16le",
        "sample_rate": config.SILK_SAMPLE_HZ,
    }
    headers = {"Authorization": f"Bearer {config.SILK_API_KEY}", "Content-Type": "application/json"}
    return requests.post(config.SILK_ENDPOINT, json=payload, headers=headers, stream=stream, timeout=15)


def synthesize_wav(text: str, lang: str = "hi") -> bytes:
    """Blocking one-shot synthesis, returns WAV bytes ('' if TTS is not configured or fails)."""
    if not enabled():
        return b""
    try:
        r = _request(prepare(text), lang, raw=False, stream=False)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning("TTS synthesis failed: %s", e)
        return b""
    body = r.content
    return body if body.startswith(b"RIFF") else audio.pcm_to_wav(body, sample_rate())


async def stream_pcm(text: str, lang: str = "hi"):
    """Async generator of raw PCM16 chunks at sample_rate().

    Raises requests.RequestException if the request itself fails, so callers can fall back.
    """
    if not enabled():
        return
    spoken = await asyncio.to_thread(prepare, text)
    resp = await asyncio.to_thread(_request, spoken, lang, raw=True, stream=True)
    resp.raise_for_status()

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    stop = False

    def produce():
        head = b""
        header_done = False
        try:
            for chunk in resp.iter_content(chunk_size=2048):
                if stop:
                    break
                if not chunk:
                    continue
                if not header_done:
                    head += chunk
                    if len(head) < 12:
                        continue
                    if head.startswith(b"RIFF"):
                        # Streamed WAVs often carry a placeholder data size, so skip to the
                        # first byte after the "data" chunk header instead of trusting sizes.
                        idx = head.find(b"data", 12)
                        if idx == -1 or len(head) < idx + 8:
                            if len(head) < 4096:
                                continue
                            idx = 36
                        chunk = head[idx + 8 :]
                    else:
                        chunk = head
                    header_done = True
                    if not chunk:
                        continue
                loop.call_soon_threadsafe(queue.put_nowait, chunk)
            if not header_done and head:
                loop.call_soon_threadsafe(queue.put_nowait, audio.strip_wav_header(head))
        except Exception as e:  # noqa: BLE001
            log.warning("TTS stream broke: %s", e)
        finally:
            resp.close()
            loop.call_soon_threadsafe(queue.put_nowait, None)

    producer = asyncio.create_task(asyncio.to_thread(produce))
    try:
        while True:
            chunk = await queue.get()
            if chunk is None:
                break
            yield chunk
    finally:
        stop = True
        resp.close()
        await asyncio.shield(producer)
