"""Phone audio codec: Twilio Media Streams speak 8 kHz mu-law; STT wants WAV, TTS gives WAV."""
import io
import warnings
import wave

with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    import audioop


def ulaw_to_pcm16(ulaw: bytes) -> bytes:
    """8 kHz mu-law -> 8 kHz 16-bit mono PCM."""
    return audioop.ulaw2lin(ulaw, 2)


def pcm16_8k_to_wav(pcm: bytes, rate: int = 16000) -> bytes:
    """8 kHz 16-bit mono PCM -> WAV; rate=16000 resamples up for STT, rate=8000 keeps it."""
    if rate != 8000:
        pcm, _ = audioop.ratecv(pcm, 2, 1, 8000, rate, None)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def wav_to_ulaw8k(wav: bytes) -> bytes:
    """Any-rate/width/channel WAV -> raw 8 kHz mu-law."""
    with wave.open(io.BytesIO(wav), "rb") as w:
        ch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        pcm = w.readframes(w.getnframes())
    if width != 2:
        pcm = audioop.lin2lin(pcm, width, 2)
        width = 2
    if ch > 1:
        pcm = audioop.tomono(pcm, width, 0.5, 0.5) if ch == 2 else audioop.tomono(pcm, width, 1, 0)
    if rate != 8000:
        pcm, _ = audioop.ratecv(pcm, width, 1, rate, 8000, None)
    return audioop.lin2ulaw(pcm, width)


def ulaw_frames(ulaw: bytes, frame: int = 160) -> list[bytes]:
    """Split into 20 ms frames; the last is padded with mu-law silence (0xFF)."""
    out = [ulaw[i:i + frame] for i in range(0, len(ulaw), frame)]
    if out and len(out[-1]) < frame:
        out[-1] = out[-1] + b"\xff" * (frame - len(out[-1]))
    return out
