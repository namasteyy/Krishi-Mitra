import importlib

from krishi import config
from krishi.speech import phrases, tts


def test_phrase_fallbacks(monkeypatch):
    monkeypatch.setattr(config, "TTS_SCRIPT", "native")
    assert phrases.get("goodbye", "ta-IN").startswith("நன்றி")
    assert phrases.get("greet_new", "ta-IN") == phrases.PHRASES["hi"]["greet_new"]  # no Tamil greet_new
    assert phrases.get("error", "xx") == phrases.PHRASES["hi"]["error"]
    monkeypatch.setattr(config, "TTS_SCRIPT", "roman")
    assert phrases.get("goodbye", "ta-IN") == phrases.PHRASES["hi-roman"]["goodbye"]


def test_every_language_has_required_phrases():
    for code, table in phrases.PHRASES.items():
        for key in ("greet_back", "fillers", "silence", "error", "goodbye"):
            assert table.get(key), (code, key)
        assert "{district}" in table["greet_back"] and "{name}" in table["greet_back"]


def test_base_language():
    assert phrases.base("mr-IN") == "mr"
    assert phrases.base("Marathi") == "mr"
    assert phrases.base("") == "hi"


def test_azure_ssml_picks_voice_and_escapes(monkeypatch):
    monkeypatch.setattr(config, "AZURE_VOICES", {"ta-IN": "ta-IN-ValluvarNeural"})
    ssml = tts.azure_ssml("Price < 2000 & rising", "mr-IN")
    assert "mr-IN-AarohiNeural" in ssml and "xml:lang='mr-IN'" in ssml
    assert "&lt; 2000 &amp;" in ssml
    assert "ta-IN-ValluvarNeural" in tts.azure_ssml("x", "ta-IN")


def test_azure_request_shape(monkeypatch):
    monkeypatch.setattr(config, "TTS_PROVIDER", "azure")
    monkeypatch.setattr(config, "AZURE_SPEECH_KEY", "k")
    monkeypatch.setattr(config, "AZURE_SPEECH_REGION", "centralindia")
    captured = {}

    def fake_post(url, data=None, headers=None, stream=False, timeout=None, json=None):
        captured.update(url=url, data=data, headers=headers)

        class R:
            content = b"\x00\x00" * 10

            def raise_for_status(self):
                pass

        return R()

    monkeypatch.setattr(tts.requests, "post", fake_post)
    wav = tts.synthesize_wav("नमस्ते", "hi-IN")
    assert captured["url"] == "https://centralindia.tts.speech.microsoft.com/cognitiveservices/v1"
    assert captured["headers"]["Ocp-Apim-Subscription-Key"] == "k"
    assert "hi-IN-SwaraNeural" in captured["data"].decode()
    assert wav.startswith(b"RIFF") and tts.sample_rate() == 16000


def test_provider_defaults(monkeypatch):
    monkeypatch.setenv("AZURE_SPEECH_KEY", "k")
    monkeypatch.delenv("STT_PROVIDER", raising=False)
    monkeypatch.delenv("TTS_PROVIDER", raising=False)
    monkeypatch.delenv("TTS_SCRIPT", raising=False)
    try:
        importlib.reload(config)
        assert (config.STT_PROVIDER, config.TTS_PROVIDER, config.TTS_SCRIPT) == ("azure", "azure", "native")
        monkeypatch.setenv("AZURE_SPEECH_KEY", "")
        importlib.reload(config)
        assert (config.STT_PROVIDER, config.TTS_PROVIDER, config.TTS_SCRIPT) == ("deepgram", "silk", "roman")
    finally:
        monkeypatch.undo()
        importlib.reload(config)
