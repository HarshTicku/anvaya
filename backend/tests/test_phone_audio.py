import io
import math
import struct
import wave

from app.services import phone_audio as pa


def _wav(rate=24000, secs=0.5):
    pcm = b"".join(struct.pack("<h", int(8000 * math.sin(i / 20))) for i in range(int(rate * secs)))
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(pcm)
    return b.getvalue()


def test_wav_to_ulaw_length_and_roundtrip():
    u = pa.wav_to_ulaw8k(_wav())
    assert abs(len(u) - 4000) <= 8
    pcm = pa.ulaw_to_pcm16(u)
    assert len(pcm) == 2 * len(u)
    for rate in (16000, 8000):
        with wave.open(io.BytesIO(pa.pcm16_8k_to_wav(pcm, rate))) as w:
            assert w.getframerate() == rate and abs(w.getnframes() - len(u) * rate // 8000) <= 2


def test_frames_pad_with_silence():
    f = pa.ulaw_frames(b"\x01" * 250)
    assert [len(x) for x in f] == [160, 160] and f[1][-1] == 0xFF
