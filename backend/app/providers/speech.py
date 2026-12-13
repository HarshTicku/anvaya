"""STT and TTS chains, tried in the order set by STT_PROVIDERS / TTS_PROVIDERS (.env). TTS is disk-cached.
The browser is the last fallback for both."""
import base64
import hashlib
import logging
import os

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


def cache_key(name: str, language: str, text: str, fmt: str = "wav") -> str:
    """Name of the saved recording: a new voice or model gets a new one, so the old voice is never replayed."""
    suffix = "" if fmt == "wav" else f"|{fmt}"
    return hashlib.sha1(f"{name}|{MODULES[name].voice_id(language)}|{language}|{text}{suffix}".encode()).hexdigest()


def tts(text: str, language: str, fmt: str = "wav") -> tuple[str | None, str | None]:
    """fmt "wav" -> base64 WAV; "ulaw8k" -> base64 raw 8 kHz mu-law (phone). Cached per format."""
    if fmt not in ("wav", "ulaw8k"):
        raise ValueError(f"unknown tts format {fmt!r}")
    if not text:
        return None, None
    for name in _order(settings.tts_providers):
        if not _tts_ok(name):
            continue
        key = cache_key(name, language, text, fmt)
        path = os.path.join(settings.audio_dir, "tts", f"{key}.{'wav' if fmt == 'wav' else 'ulaw'}")
        try:
            if os.path.exists(path):
                with open(path, "rb") as f:
                    return base64.b64encode(f.read()).decode(), name
            with timing.call(f"tts:{name}"):
                data = MODULES[name].tts(text, language)
            if fmt == "ulaw8k":
                from app.services import phone_audio
                try:
                    data = phone_audio.wav_to_ulaw8k(data)
                except Exception as e:  # unreadable WAV from this provider: try the next one
                    raise ProviderError(f"wav->ulaw8k: {e}")
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(data)
            except OSError:
                pass
            return base64.b64encode(data).decode(), name
        except ProviderError as e:
            log.warning("%s TTS failed: %s", name, e)
    return None, None
