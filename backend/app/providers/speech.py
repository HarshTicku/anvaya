"""STT and TTS chains, tried in the order set by STT_PROVIDERS / TTS_PROVIDERS (.env). TTS is disk-cached.
The browser is the last fallback for both."""
import base64
import contextvars
import hashlib
import io
import logging
import os
import re
import wave
from concurrent.futures import ThreadPoolExecutor

from app.config import settings
from app.providers import ProviderError, gemini, openai_api, sarvam
from app.services import timing

log = logging.getLogger("anvaya.speech")
MODULES = {"sarvam": sarvam, "gemini": gemini, "openai": openai_api}


def _order(setting: str) -> list[str]:
    return [n.strip() for n in setting.split(",") if n.strip() in MODULES]


def _tts_ok(name: str) -> bool:
    return gemini.tts_available() if name == "gemini" else MODULES[name].available()


def stt_providers() -> list[str]:
    return [n for n in _order(settings.stt_providers) if MODULES[n].available()]


def tts_provider() -> str:
    return next((n for n in _order(settings.tts_providers) if _tts_ok(n)), "browser")


def stt(wav: bytes, language: str, hints: list[str], conversation=None, call_id=None) -> tuple[str, str]:
    # Next provider only on an error — NOT when one heard no words: silence passed on to another
    # model is exactly how an invented "haan le li" would get in.
    for name in stt_providers():
        try:
            with timing.call(f"stt:{name}"):
                return MODULES[name].transcribe(wav, language, hints), name
        except ProviderError as e:
            log.warning("%s STT failed, trying next: %s", name, e)
    raise ProviderError("no_server_stt")


SENTENCE_GAP_S = 0.12  # pause put between separately voiced sentences
_SPLIT = re.compile(r"(?<=[.?!\u0964])\s+")  # . ? ! and the Devanagari danda


def sentences(text: str) -> list[str]:
    return [p for p in (x.strip() for x in _SPLIT.split(text or "")) if p]


def cache_key(name: str, language: str, text: str, fmt: str = "wav") -> str:
    """Name of the saved recording: a new voice or model gets a new one, so the old voice is never replayed."""
    suffix = "" if fmt == "wav" else f"|{fmt}"
    return hashlib.sha1(f"{name}|{MODULES[name].voice_id(language)}|{language}|{text}{suffix}".encode()).hexdigest()


def _path(name: str, language: str, text: str, fmt: str) -> str:
    key = cache_key(name, language, text, fmt)
    return os.path.join(settings.audio_dir, "tts", f"{key}.{'wav' if fmt == 'wav' else 'ulaw'}")


def _save(path: str, data: bytes) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    except OSError:
        pass


def _tts_one(text: str, language: str, fmt: str, only: str | None = None) -> tuple[bytes | None, str | None]:
    """One piece of text -> raw audio bytes from the first provider that works (or `only`). Disk-cached."""
    for name in _order(settings.tts_providers):
        if (only and name != only) or not _tts_ok(name):
            continue
        path = _path(name, language, text, fmt)
        try:
            if os.path.exists(path):
                with open(path, "rb") as f:
                    return f.read(), name
            with timing.call(f"tts:{name}"):
                data = MODULES[name].tts(text, language)
            if fmt == "ulaw8k":
                from app.services import phone_audio
                try:
                    data = phone_audio.wav_to_ulaw8k(data)
                except Exception as e:  # unreadable WAV from this provider: try the next one
                    raise ProviderError(f"wav->ulaw8k: {e}")
            _save(path, data)
            return data, name
        except ProviderError as e:
            log.warning("%s TTS failed: %s", name, e)
    return None, None


def _join(parts: list[bytes], fmt: str) -> bytes | None:
    """Concatenate audio pieces with a short pause; None if the WAVs don't share one format."""
    if fmt == "ulaw8k":
        return (b"\xff" * int(8000 * SENTENCE_GAP_S)).join(parts)  # 0xFF = mu-law silence
    try:
        frames, params = [], None
        for b in parts:
            with wave.open(io.BytesIO(b), "rb") as w:
                p = (w.getnchannels(), w.getsampwidth(), w.getframerate())
                if params and p != params:
                    return None
                params = p
                frames.append(w.readframes(w.getnframes()))
        ch, width, rate = params
        gap = b"\x00" * (int(rate * SENTENCE_GAP_S) * ch * width)
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(ch); w.setsampwidth(width); w.setframerate(rate)
            w.writeframes(gap.join(frames))
        return out.getvalue()
    except (wave.Error, EOFError, TypeError):
        return None


def _tts_bytes(text: str, language: str, fmt: str) -> tuple[bytes | None, str | None]:
    """A line of several sentences is voiced sentence by sentence (each cached, the new ones in parallel), so a
    reply made of sentences Anvaya has said before ("Achha. Metformin ... le li?") needs no fresh TTS at all."""
    first = next((n for n in _order(settings.tts_providers) if _tts_ok(n)), None)
    if first and os.path.exists(_path(first, language, text, fmt)):
        return _tts_one(text, language, fmt)  # this exact line is cached whole
    parts = sentences(text)
    if len(parts) < 2:
        return _tts_one(text, language, fmt)
    with ThreadPoolExecutor(max_workers=min(4, len(parts))) as pool:
        ctxs = [contextvars.copy_context() for _ in parts]  # copied HERE, so the turn's timing sees each piece
        got = list(pool.map(lambda c, t: c.run(_tts_one, t, language, fmt), ctxs, parts))
    names = {n for _, n in got}
    if None in names or len(names) != 1:
        # a piece failed, or pieces came from different voices: retry the pieces on one provider, else whole line
        name = next((n for n in _order(settings.tts_providers) if n in names), None)  # the preferred voice
        if name:
            got = [g if g[1] == name else _tts_one(t, language, fmt, only=name) for g, t in zip(got, parts)]
        if not name or any(n != name for _, n in got):
            return _tts_one(text, language, fmt)
    joined = _join([b for b, _ in got], fmt)
    if joined is None:
        return _tts_one(text, language, fmt)
    return joined, got[0][1]


def tts(text: str, language: str, fmt: str = "wav") -> tuple[str | None, str | None]:
    """fmt "wav" -> base64 WAV; "ulaw8k" -> base64 raw 8 kHz mu-law (phone). Cached per format."""
    if fmt not in ("wav", "ulaw8k"):
        raise ValueError(f"unknown tts format {fmt!r}")
    if not text:
        return None, None
    data, name = _tts_bytes(text, language, fmt)
    return (base64.b64encode(data).decode(), name) if data else (None, None)
