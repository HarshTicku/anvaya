"""Ollama provider: a local LLM on the same machine (or the LAN), for answer understanding with no internet
and no API bill. Select it with LLM_PROVIDERS, e.g. "openai,ollama" (cloud first, local if the network drops)
or "ollama" alone. It is used only if the Ollama server answers; otherwise it is skipped like a missing key."""
import json
import logging
import time

import httpx

from app.config import settings
from app.providers import ProviderError

log = logging.getLogger("anvaya.ollama")
_PING_TTL = 30.0
_ping: tuple[float, bool] = (float("-inf"), False)  # never checked (monotonic time can be < 30 s on a fresh machine)


def available() -> bool:
    """Cached reachability check, so a stopped server costs one fast ping per 30 s, not one per answer."""
    global _ping
    now = time.monotonic()
    if now - _ping[0] < _PING_TTL:
        return _ping[1]
    ok = False
    if settings.ollama_url and settings.ollama_model:
        try:
            r = httpx.get(f"{settings.ollama_url}/api/tags", timeout=0.5)
            names = {m.get("name") for m in r.json().get("models", [])} if r.status_code == 200 else set()
            ok = settings.ollama_model in names or f"{settings.ollama_model}:latest" in names
            if r.status_code == 200 and not ok:
                log.warning("ollama is running but model %s is not pulled", settings.ollama_model)
        except (httpx.HTTPError, ValueError):
            ok = False
    _ping = (now, ok)
    return ok


def _chat(prompt: str, timeout: float, fmt=None) -> str:
    body = {"model": settings.ollama_model, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "keep_alive": "30m", "options": {"temperature": 0}}
    if fmt is not None:
        body["format"] = fmt
    try:
        r = httpx.post(f"{settings.ollama_url}/api/chat", json=body, timeout=timeout)
    except httpx.HTTPError as e:
        raise ProviderError(f"ollama: {e}") from e
    if r.status_code != 200:
        raise ProviderError(f"ollama {r.status_code}: {r.text[:200]}")
    try:
        return r.json()["message"]["content"] or ""
    except (ValueError, KeyError) as e:
        raise ProviderError(f"ollama bad response: {e}") from e


def generate_json(prompt: str, schema, timeout: float = 10.0, **_) -> dict:
    """Structured output: Ollama constrains decoding to the JSON schema, so a small model can't break the format."""
    try:
        return json.loads(_chat(prompt, min(timeout, settings.ollama_timeout_s), fmt=schema.model_json_schema()))
    except json.JSONDecodeError as e:
        raise ProviderError(f"ollama bad json: {e}") from e


def generate_text(prompt: str, timeout: float = 10.0) -> str:
    return _chat(prompt, max(timeout, settings.ollama_timeout_s)).strip()


def warm() -> None:
    """Load the model into memory ahead of the first call (the first load takes seconds)."""
    if available():
        try:
            _chat("ok", 60.0)
        except ProviderError as e:
            log.warning("ollama warm-up failed: %s", e)
