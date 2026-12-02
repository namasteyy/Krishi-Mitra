import math
import struct

from krishi import audio, phone


def _tone(rate, ms):
    n = rate * ms // 1000
    return b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate))) for i in range(n))


def test_encoder_chunking_matches_one_shot():
    pcm = _tone(24000, 400)
    whole = audio.pcm_to_frames(pcm, 24000)
    enc = audio.UlawEncoder(24000)
    pieces = []
    for i in range(0, len(pcm), 777):  # odd-sized network chunks
        pieces += enc.feed(pcm[i:i + 777])
    pieces += enc.flush()
    assert all(len(f) == audio.FRAME_BYTES for f in pieces)
    assert b"".join(pieces) == b"".join(whole)
    assert len(whole) == 20  # 400 ms / 20 ms


def test_wav_roundtrip():
    pcm = _tone(16000, 50)
    assert audio.strip_wav_header(audio.pcm_to_wav(pcm, 16000)) == pcm
    assert audio.strip_wav_header(pcm) == pcm


def test_split_sentences_merges_short_pieces():
    done, rest = phone.split_sentences("Ji haan. Indore mandi mein gehun ka bhav 2500 rupaye hai. Aur")
    assert done == ["Ji haan. Indore mandi mein gehun ka bhav 2500 rupaye hai."]
    assert rest == "Aur"
    done, rest = phone.split_sentences("आज इंदौर मंडी में गेहूं का भाव पच्चीस सौ है। कल")
    assert len(done) == 1 and rest == "कल"


def test_caller_from_webhook():
    assert phone.caller_from_webhook({"Direction": "inbound", "From": "+91999", "To": "+1555"}) == "+91999"
    assert phone.caller_from_webhook({"Direction": "outbound-api", "From": "+1555", "To": "+91999"}) == "+91999"
    assert phone.caller_from_webhook({"Direction": "inbound", "From": "client:farmer_browser"}) == ""
