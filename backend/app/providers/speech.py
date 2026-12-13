"""STT and TTS chains, tried in the order set by STT_PROVIDERS / TTS_PROVIDERS (.env). TTS is disk-cached.
The browser is the last fallback for both."""
import base64
import hashlib
import logging
import os

from app.config import settings
from app.providers import ProviderError, gemini, openai_api, sarvam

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
            return MODULES[name].transcribe(wav, language, hints), name
        except ProviderError as e:
            log.warning("%s STT failed, trying next: %s", name, e)
    raise ProviderError("no_server_stt")


def tts(text: str, language: str) -> tuple[str | None, str | None]:
    if not text:
        return None, None
    for name in _order(settings.tts_providers):
        if not _tts_ok(name):
            continue
        key = hashlib.sha1(f"{name}|{MODULES[name].voice_id(language)}|{language}|{text}".encode()).hexdigest()
        path = os.path.join(settings.audio_dir, "tts", f"{key}.wav")
        try:
            if os.path.exists(path):
                with open(path, "rb") as f:
                    return base64.b64encode(f.read()).decode(), name
            wav = MODULES[name].tts(text, language)
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(wav)
            except OSError:
                pass
            return base64.b64encode(wav).decode(), name
        except ProviderError as e:
            log.warning("%s TTS failed: %s", name, e)
    return None, None
