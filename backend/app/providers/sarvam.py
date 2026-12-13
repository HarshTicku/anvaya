"""Sarvam AI: speech-to-text (saaras) and text-to-speech (bulbul) for Indian languages.
Docs: https://docs.sarvam.ai"""
import base64
import logging

import httpx

from app import locales
from app.config import settings
from app.providers import ProviderError

log = logging.getLogger("anvaya.sarvam")
BASE = "https://api.sarvam.ai"
BCP47 = locales.table("bcp47")
# Romanized ("translit") or native-script ("transcribe") speech-to-text output
STT_MODE = locales.table("stt_mode")


def available() -> bool:
    return bool(settings.sarvam_api_key)


def _speaker(language: str) -> str:
    """A voice set for the language in the environment, else in its locale file, else the default voice."""
    return (getattr(settings, f"sarvam_tts_voice_{language}", None) or locales.ALL.get(language, {}).get("voice")
            or settings.sarvam_tts_voice)


def voice_id(language: str) -> str:
    return f"{settings.sarvam_tts_model}/{_speaker(language)}"


def _headers() -> dict:
    return {"api-subscription-key": settings.sarvam_api_key}


def transcribe(wav: bytes, language: str, hints: list[str] | None = None, *_, **__) -> str:
    if not available():
        raise ProviderError("sarvam unavailable")
    try:
        r = httpx.post(f"{BASE}/speech-to-text", headers=_headers(), timeout=15,
                       files={"file": ("turn.wav", wav, "audio/wav")},
                       data={"model": settings.sarvam_stt_model, "mode": STT_MODE.get(language, "transcribe"),
                             "language_code": BCP47.get(language, "unknown")})
        if r.status_code != 200:
            raise ProviderError(f"sarvam stt {r.status_code}: {r.text[:200]}")
        return (r.json().get("transcript") or "").strip()
    except httpx.HTTPError as e:
        raise ProviderError(f"sarvam stt: {e}") from e


def tts(text: str, language: str) -> bytes:
    """Returns WAV bytes."""
    if not available():
        raise ProviderError("sarvam unavailable")
    try:
        r = httpx.post(f"{BASE}/text-to-speech", headers=_headers(), timeout=20,
                       json={"text": text[:2400], "target_language_code": BCP47.get(language, "hi-IN"),
                             "model": settings.sarvam_tts_model, "speaker": _speaker(language),
                             "pace": 0.9})
        if r.status_code != 200:
            raise ProviderError(f"sarvam tts {r.status_code}: {r.text[:200]}")
        return base64.b64decode(r.json()["audios"][0])
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        raise ProviderError(f"sarvam tts: {e}") from e
