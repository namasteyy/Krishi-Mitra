"""Simulated phone call: fake Twilio socket, fake STT messages, fake Gemini and TTS."""

import asyncio
import json
import time

import pytest

from krishi.speech import stt, tts
from krishi.telephony import call as call_module


class FakeWS:
    def __init__(self):
        self.sent = []

    async def send_text(self, s):
        self.sent.append(json.loads(s))

    async def close(self):
        pass

    def events(self, kind):
        return [m for m in self.sent if m["event"] == kind]


class FakeChat:
    def __init__(self, chunks, delay=0.0):
        self.chunks, self.delay, self.messages = chunks, delay, []

    def send_message_stream(self, msg):
        self.messages.append(msg)
        for c in self.chunks:
            time.sleep(self.delay)
            yield type("Chunk", (), {"text": c})()


@pytest.fixture
def call(monkeypatch):
    async def fake_stream(text, lang="hi"):
        for _ in range(3):
            await asyncio.sleep(0.01)
            yield b"\x00\x10" * 2400  # 100 ms at 24 kHz

    monkeypatch.setattr(tts, "enabled", lambda: True)
    monkeypatch.setattr(tts, "stream_pcm", fake_stream)
    monkeypatch.setattr(
        call_module.chats,
        "get",
        lambda *a, **k: FakeChat(
            ["Indore mandi mein gehun ka bhav ", "2500 rupaye quintal hai. ", "Aur kya jaanna hai?"]
        ),
    )
    monkeypatch.setattr(tts, "sample_rate", lambda: 24000)
    c = call_module.Call(FakeWS(), "MZ1", "CA1234567890", "", "host")
    c.dg = stt.DeepgramSTT(c)  # parse Deepgram-shaped messages through the real provider code
    return c


def results(text, is_final=True, speech_final=True):
    return {
        "type": "Results",
        "is_final": is_final,
        "speech_final": speech_final,
        "channel": {"alternatives": [{"transcript": text}]},
    }


async def _drain(c):
    while c.turn_task and not c.turn_task.done():
        await asyncio.sleep(0.01)


def test_turn_streams_sentences_with_marks(call):
    async def run():
        await call.dg.handle(results("gehun ka bhav", is_final=True, speech_final=False))
        assert call.turn_task is None  # waits for end of speech
        await call.dg.handle({"type": "UtteranceEnd"})
        await _drain(call)

    asyncio.run(run())
    assert call.chat.messages == ["gehun ka bhav"]
    assert len(call.ws.events("media")) > 0
    assert len(call.ws.events("mark")) == 2  # two sentences -> two TTS calls
    assert call.speaking  # until Twilio acknowledges playback
    for m in call.ws.events("mark"):
        call.on_mark(m["mark"]["name"])
    assert not call.speaking


def test_barge_in_clears_audio(call):
    async def run():
        task = asyncio.create_task(
            call.speak("Namaste, main Kisan Sahayak hoon, aap kahan se bol rahe hain?")
        )
        await asyncio.sleep(0.015)
        assert call.speaking
        await call.dg.handle(results("ek", is_final=False, speech_final=False))  # 1 word: ignored
        assert not call.ws.events("clear")
        await call.dg.handle(results("ruko bhai mera sawal", is_final=False, speech_final=False))
        await task

    asyncio.run(run())
    assert call.ws.events("clear")
    assert not call.speaking
    assert not call.ws.events("mark")  # interrupted speech is not marked as finished


def test_new_utterance_supersedes_pending_reply(call, monkeypatch):
    slow = FakeChat(["Pehla jawab jo bahut der se aaya hai. "], delay=0.2)
    call.chat = slow

    async def run():
        call.on_utterance("pehla sawal")
        await asyncio.sleep(0.05)
        call.chat = FakeChat(["Doosra jawab turant aa gaya hai yahan. "])
        call.on_utterance("doosra sawal")
        await _drain(call)
        await asyncio.sleep(0.3)

    asyncio.run(run())
    assert call.turn_id == 2
    assert len(call.ws.events("mark")) == 1


def test_gemini_error_speaks_apology(call):
    class Broken:
        def send_message_stream(self, msg):
            raise RuntimeError("quota")
            yield  # pragma: no cover

    call.chat = Broken()

    async def run():
        call.on_utterance("hello")
        await _drain(call)

    asyncio.run(run())
    assert len(call.ws.events("mark")) == 1


def test_azure_final_sets_language_and_tags_utterance(call, monkeypatch):
    from krishi import config

    monkeypatch.setattr(config, "STT_PROVIDER", "azure")
    monkeypatch.setattr(config, "TTS_SCRIPT", "native")
    seen = []
    monkeypatch.setattr(call, "on_utterance", seen.append)

    async def run():
        await call.stt_final("आज कांद्याचा भाव काय आहे", "mr-IN", True)

    asyncio.run(run())
    assert call.lang == "mr-IN"
    assert seen == ["[Caller is speaking Marathi] आज कांद्याचा भाव काय आहे"]
    assert call.phrase("silence").startswith("तुम्ही")


def test_stt_failure_restarts_then_gives_up(call, monkeypatch):
    starts = []

    class Flaky:
        def __init__(self, listener):
            pass

        async def start(self):
            starts.append(1)
            raise RuntimeError("no network")

        async def close(self):
            pass

    monkeypatch.setattr(stt, "create", Flaky)
    ended = []

    async def fake_end():
        ended.append(1)

    monkeypatch.setattr(call, "end_call", fake_end)

    async def run():
        await call.stt_closed("socket dropped")
        await call.stt_closed("socket dropped")
        await call.stt_closed("socket dropped")

    asyncio.run(run())
    assert len(starts) == 2 and ended
