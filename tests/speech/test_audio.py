import math
import struct

from krishi.speech import audio


def _tone(rate, ms):
    n = rate * ms // 1000
    return b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate))) for i in range(n))


def test_encoder_chunking_matches_one_shot():
    pcm = _tone(24000, 400)
    whole = audio.pcm_to_frames(pcm, 24000)
    enc = audio.UlawEncoder(24000)
    pieces = []
    for i in range(0, len(pcm), 777):  # odd-sized network chunks
        pieces += enc.feed(pcm[i : i + 777])
    pieces += enc.flush()
    assert all(len(f) == audio.FRAME_BYTES for f in pieces)
    assert b"".join(pieces) == b"".join(whole)
    assert len(whole) == 20  # 400 ms / 20 ms


def test_wav_roundtrip():
    pcm = _tone(16000, 50)
    assert audio.strip_wav_header(audio.pcm_to_wav(pcm, 16000)) == pcm
    assert audio.strip_wav_header(pcm) == pcm
