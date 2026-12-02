"""Text-to-speech via Silk, streaming (phone) and one-shot (web)."""
import asyncio
import logging
import re

import requests

from . import audio, config, llm

log = logging.getLogger("krishi.tts")

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_MARKDOWN = re.compile(r"[*#_`>~]+")


def enabled() -> bool:
    return bool(config.SILK_ENDPOINT and config.SILK_API_KEY)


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


def _payload(text: str) -> dict:
    return {
        "text": text,
        "model": config.SILK_VOICE_ID,
        "voice_id": config.SILK_VOICE_ID,
        "format": "pcm_s16le",
        "sample_rate": config.SILK_SAMPLE_HZ,
    }


def _headers() -> dict:
    return {"Authorization": f"Bearer {config.SILK_API_KEY}", "Content-Type": "application/json"}


def synthesize_wav(text: str) -> bytes:
    """Blocking one-shot synthesis, returns WAV bytes ('' if TTS is not configured or fails)."""
    if not enabled():
        return b""
    try:
        r = requests.post(config.SILK_ENDPOINT, json=_payload(prepare(text)), headers=_headers(), timeout=20)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning("Silk synthesis failed: %s", e)
        return b""
    body = r.content
    return body if body.startswith(b"RIFF") else audio.pcm_to_wav(body, config.SILK_SAMPLE_HZ)


async def stream_pcm(text: str):
    """Async generator of raw PCM16 chunks from Silk's streaming response.

    Raises requests.RequestException if the request itself fails, so callers can fall back.
    """
    if not enabled():
        return
    spoken = await asyncio.to_thread(prepare, text)
    resp = await asyncio.to_thread(
        requests.post, config.SILK_ENDPOINT, json=_payload(spoken), headers=_headers(), stream=True, timeout=15
    )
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
                        chunk = head[idx + 8:]
                    else:
                        chunk = head
                    header_done = True
                    if not chunk:
                        continue
                loop.call_soon_threadsafe(queue.put_nowait, chunk)
            if not header_done and head:
                loop.call_soon_threadsafe(queue.put_nowait, audio.strip_wav_header(head))
        except Exception as e:  # noqa: BLE001
            log.warning("Silk stream broke: %s", e)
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
