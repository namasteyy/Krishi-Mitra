"""Audio helpers: WAV wrapping and PCM -> 8 kHz mu-law frames for Twilio."""

import struct

import audioop

TWILIO_RATE = 8000
FRAME_BYTES = 160  # 20 ms of 8 kHz mu-law


def pcm_to_wav(pcm: bytes, sample_rate: int) -> bytes:
    """Wrap mono 16-bit PCM in a 44-byte WAV header."""
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(pcm),
        b"WAVE",
        b"fmt ",
        16,
        1,
        1,
        sample_rate,
        sample_rate * 2,
        2,
        16,
        b"data",
        len(pcm),
    )
    return header + pcm


def strip_wav_header(data: bytes) -> bytes:
    """Return the PCM payload of a WAV file (walks chunks, so non-44-byte headers work too)."""
    if not data.startswith(b"RIFF") or data[8:12] != b"WAVE":
        return data
    pos = 12
    while pos + 8 <= len(data):
        cid, size = data[pos : pos + 4], struct.unpack("<I", data[pos + 4 : pos + 8])[0]
        if cid == b"data":
            return data[pos + 8 : pos + 8 + size]
        pos += 8 + size + (size & 1)
    return data[44:]


class UlawEncoder:
    """Streaming PCM16 -> 8 kHz mu-law in 20 ms frames.

    Keeps resampler state and leftover bytes between chunks, so feeding audio in arbitrary
    network-sized pieces doesn't produce clicks at chunk boundaries.
    """

    def __init__(self, src_rate: int):
        self.src_rate = src_rate
        self._state = None
        self._odd = b""
        self._pending = b""

    def feed(self, pcm: bytes) -> list:
        pcm = self._odd + pcm
        if len(pcm) % 2:
            self._odd, pcm = pcm[-1:], pcm[:-1]
        else:
            self._odd = b""
        if not pcm:
            return []
        if self.src_rate != TWILIO_RATE:
            pcm, self._state = audioop.ratecv(pcm, 2, 1, self.src_rate, TWILIO_RATE, self._state)
        self._pending += audioop.lin2ulaw(pcm, 2)
        n = len(self._pending) // FRAME_BYTES * FRAME_BYTES
        frames = [self._pending[i : i + FRAME_BYTES] for i in range(0, n, FRAME_BYTES)]
        self._pending = self._pending[n:]
        return frames

    def flush(self) -> list:
        if not self._pending:
            return []
        frame = self._pending + b"\xff" * (FRAME_BYTES - len(self._pending))  # 0xFF = mu-law silence
        self._pending = b""
        return [frame]


def pcm_to_frames(pcm: bytes, src_rate: int) -> list:
    enc = UlawEncoder(src_rate)
    return enc.feed(pcm) + enc.flush()
