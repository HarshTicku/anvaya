"""Answer understanding / translation: tries settings.llm_providers in order (openai, gemini, ollama)."""
import logging

from app.config import settings
from app.providers import ProviderError, gemini, ollama, openai_api

log = logging.getLogger("anvaya.llm")
MODULES = {"openai": openai_api, "gemini": gemini, "ollama": ollama}


def _order() -> list[str]:
    return [n.strip() for n in settings.llm_providers.split(",") if n.strip() in MODULES]


def _usable() -> list[str]:
    return [n for n in _order() if MODULES[n].available()]


def usable() -> list[str]:
    return _usable()


def module(name: str):
    return MODULES[name]


def available() -> bool:
    return bool(_usable())


def name() -> str:
    u = _usable()
    return u[0] if u else "keywords"


def _try(method: str, *args, **kw):
    last: Exception | None = None
    for n in _usable():
        try:
            return getattr(MODULES[n], method)(*args, **kw)
        except ProviderError as e:
            log.warning("%s %s failed, trying next: %s", n, method, e)
            last = e
    raise last or ProviderError("no llm provider")


def generate_json(prompt: str, schema, timeout: float = 10.0) -> dict:
    return _try("generate_json", prompt, schema, timeout=timeout)


def generate_text(prompt: str, timeout: float = 10.0) -> str:
    return _try("generate_text", prompt, timeout=timeout)
