"""Local LLM provider (Ollama). The server is mocked: tests never need it running."""
import httpx
import pytest

from app.config import settings
from app.engine import nlu
from app.providers import ProviderError, llm, ollama
from app.schemas import MedInfo, NLUContext, NLUCore


@pytest.fixture(autouse=True)
def fresh_ping(monkeypatch):
    monkeypatch.setattr(ollama, "_ping", (float("-inf"), False))
    monkeypatch.setattr(settings, "ollama_model", "qwen2.5:7b")


class Resp:
    def __init__(self, status=200, data=None, text=""):
        self.status_code, self._data, self.text = status, data, text

    def json(self):
        return self._data


def tags(*names):
    return lambda url, timeout: Resp(200, {"models": [{"name": n} for n in names]})


def test_available_when_the_model_is_pulled(monkeypatch):
    monkeypatch.setattr(httpx, "get", tags("qwen2.5:7b", "gemma3:4b"))
    assert ollama.available()


def test_not_available_when_the_model_is_missing(monkeypatch):
    monkeypatch.setattr(httpx, "get", tags("gemma3:4b"))
    assert not ollama.available()


def test_not_available_when_the_server_is_down(monkeypatch):
    def down(url, timeout):
        raise httpx.ConnectError("refused")
    monkeypatch.setattr(httpx, "get", down)
    assert not ollama.available()


def test_the_ping_is_cached(monkeypatch):
    calls = []
    monkeypatch.setattr(httpx, "get", lambda url, timeout: calls.append(1) or Resp(200, {"models": [{"name": "qwen2.5:7b"}]}))
    assert ollama.available() and ollama.available()
    assert len(calls) == 1


def test_generate_json_sends_the_schema_and_parses(monkeypatch):
    sent = {}

    def post(url, json, timeout):
        sent.update(json)
        return Resp(200, {"message": {"content": '{"intent": "taken", "status": "taken", "confidence": 0.9}'}})
    monkeypatch.setattr(httpx, "post", post)
    out = ollama.generate_json("prompt", NLUCore)
    assert out["intent"] == "taken"
    assert sent["format"]["properties"]["intent"]  # constrained decoding to the schema
    assert sent["options"]["temperature"] == 0 and sent["stream"] is False


@pytest.mark.parametrize("resp", [Resp(500, text="boom"), Resp(200, {"message": {"content": "not json"}})])
def test_generate_json_failures_are_provider_errors(monkeypatch, resp):
    monkeypatch.setattr(httpx, "post", lambda url, json, timeout: resp)
    with pytest.raises(ProviderError):
        ollama.generate_json("prompt", NLUCore)


@pytest.mark.real_nlu
def test_nlu_uses_ollama_when_selected(monkeypatch):
    monkeypatch.setattr(settings, "llm_providers", "ollama")
    monkeypatch.setattr(httpx, "get", tags("qwen2.5:7b"))
    monkeypatch.setattr(httpx, "post", lambda url, json, timeout: Resp(
        200, {"message": {"content": '{"intent": "not_taken", "status": "missed", "confidence": 0.9}'}}))
    c = NLUContext(language="hi", expect="dose", current_medicine_id=1,
                   medicines=[MedInfo(id=1, brand="Metformin")])
    assert llm.usable() == ["ollama"]
    r = nlu.classify("nahi li", c)
    assert (r.intent, r.status, r.source) == ("not_taken", "missed", None)


@pytest.mark.real_nlu
def test_ollama_down_falls_back_to_the_offline_classifier(monkeypatch):
    monkeypatch.setattr(settings, "llm_providers", "ollama")
    monkeypatch.setattr(httpx, "get", tags())  # running, model missing
    c = NLUContext(language="hi", expect="dose", current_medicine_id=1, medicines=[MedInfo(id=1, brand="Metformin")])
    r = nlu.classify("haan le li", c)
    assert (r.status, r.source) == ("taken", "offline")
