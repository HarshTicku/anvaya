"""Google Gemini: answer understanding (strict JSON), translation, TTS, fallback STT."""
import base64
import io
import json
import time
import logging
import wave

import httpx
from pydantic import BaseModel

from app import locales
from app.config import settings
from app.providers import ProviderError

log = logging.getLogger("anvaya.gemini")
_client = None
BASE = "https://generativelanguage.googleapis.com/v1beta"

LANG_NAMES = locales.table("name")


def _scripts() -> str:
    """"Hindi/Marathi in romanized Latin script, Tamil in Tamil script": how to write each language down."""
    roman = [d["name"] for d in locales.ALL.values() if d["stt_script"] == "romanized"]
    native = [f"{d['name']} in {d['name']} script" for c, d in locales.ALL.items()
              if d["stt_script"] == "native" and c != locales.BASE]
    return ", ".join([f"{'/'.join(roman)} in romanized Latin script"] + native)


def available() -> bool:
    return bool(settings.gemini_api_key)


def tts_available() -> bool:
    return available() and bool(settings.gemini_tts_model)


FALLBACK_BUDGET_S = 3.0
RETRYABLE = ("503", "429", "404", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "NOT_FOUND", "high demand")


def _models() -> list[str]:
    return list(dict.fromkeys([settings.gemini_model, *settings.gemini_fallback_models]))


def _generate(contents, config_kwargs: dict, timeout: float):
    """generate_content on the primary model, falling back to lighter models when overloaded/retired."""
    client, types, http = _get_client(timeout)
    last = None
    started = time.monotonic()
    for model in _models():
        if last is not None and time.monotonic() - started > FALLBACK_BUDGET_S:
            break  # a live call can't wait for a chain of overloaded models; keywords take over
        try:
            return client.models.generate_content(
                model=model, contents=contents,
                config=types.GenerateContentConfig(http_options=http, **config_kwargs))
        except Exception as e:  # noqa: BLE001
            last = e
            if not any(k in str(e) for k in RETRYABLE):
                break
            log.warning("gemini model %s unavailable, trying next: %s", model, str(e)[:120])
    raise last


def _get_client(timeout: float):
    global _client
    from google import genai
    from google.genai import types
    if _client is None:
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client, types, types.HttpOptions(timeout=int(timeout * 1000))


def generate_json(prompt: str, schema: type[BaseModel], timeout: float = 10.0) -> dict:
    if not available():
        raise ProviderError("gemini unavailable")
    try:
        resp = _generate(prompt, dict(response_mime_type="application/json",
                                      response_json_schema=_clean_schema(schema), temperature=0), timeout)
        return json.loads(resp.text)
    except Exception as e:  # noqa: BLE001 — any failure falls back
        log.warning("gemini generate_json failed: %s", e)
        raise ProviderError(str(e)) from e


def generate_text(prompt: str, timeout: float = 10.0) -> str:
    if not available():
        raise ProviderError("gemini unavailable")
    try:
        resp = _generate(prompt, dict(temperature=0), timeout)
        return (resp.text or "").strip()
    except Exception as e:  # noqa: BLE001
        log.warning("gemini generate_text failed: %s", e)
        raise ProviderError(str(e)) from e


def transcribe(wav: bytes, language: str, hints: list[str], **_) -> str:
    if not available():
        raise ProviderError("gemini unavailable")
    try:
        client, types, http = _get_client(15.0)
        prompt = (f"Transcribe this phone audio of an elderly Indian patient speaking mostly "
                  f"{LANG_NAMES.get(language, 'Hindi')} (may mix English). Output only the verbatim transcript, "
                  f"{_scripts()}. If there is no speech output nothing. "
                  f"Words likely to appear: {', '.join(hints[:40])}.")
        resp = _generate([prompt, types.Part.from_bytes(data=wav, mime_type="audio/wav")], dict(temperature=0), 15.0)
        return (resp.text or "").strip()
    except Exception as e:  # noqa: BLE001
        log.warning("gemini transcribe failed: %s", e)
        raise ProviderError(str(e)) from e


def voice_id(language: str) -> str:
    return f"{settings.gemini_tts_model}/{settings.gemini_tts_voice}"


def tts(text: str, language: str) -> bytes:
    """Returns WAV bytes. Plain REST: google-genai's speech request is rejected by the API (400)."""
    if not tts_available():
        raise ProviderError("gemini tts unavailable")
    # A short style note: asking for slow or unhurried speech made the audio two to three times too long.
    prompt = (f"Say this in {LANG_NAMES.get(language, 'Hindi')}, warmly and respectfully, at a normal conversational "
              f"pace, like a young Indian woman chatting with an elderly relative on the phone:\n{text}")
    voice = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": settings.gemini_tts_voice}}}
    try:
        r = httpx.post(f"{BASE}/models/{settings.gemini_tts_model}:generateContent",
                       headers={"x-goog-api-key": settings.gemini_api_key}, timeout=20,
                       json={"contents": [{"parts": [{"text": prompt}]}],
                             "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": voice}})
        if r.status_code != 200:
            raise ProviderError(f"gemini tts {r.status_code}: {r.text[:200]}")
        part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
        mime = part.get("mimeType", "")
        rate = int(mime.split("rate=")[1].split(";")[0]) if "rate=" in mime else 24000
        return pcm_to_wav(base64.b64decode(part["data"]), rate)
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        raise ProviderError(f"gemini tts: {e}") from e


def pcm_to_wav(pcm: bytes, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def _clean_schema(schema: type[BaseModel]) -> dict:
    return schema.model_json_schema()
