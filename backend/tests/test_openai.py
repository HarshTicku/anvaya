"""Providers are picked from .env (LLM_PROVIDERS / STT_PROVIDERS / TTS_PROVIDERS), tried in order."""
from app.config import settings
from app.providers import ProviderError, gemini, llm, openai_api, sarvam, speech
from app.schemas import NLUResult


def test_llm_order_from_settings(monkeypatch):
    monkeypatch.setattr(settings, "llm_providers", "openai,gemini")
    monkeypatch.setattr(openai_api, "available", lambda: True)
    monkeypatch.setattr(openai_api, "generate_json", lambda p, s, **k: {"intent": "yes", "confidence": 0.9})
    monkeypatch.setattr(gemini, "available", lambda: True)
    monkeypatch.setattr(gemini, "generate_json", lambda *a, **k: (_ for _ in ()).throw(AssertionError("gemini called")))
    assert llm.generate_json("p", NLUResult)["intent"] == "yes"
    assert llm.name() == "openai"


def test_llm_falls_back_to_gemini(monkeypatch):
    monkeypatch.setattr(settings, "llm_providers", "openai,gemini")
    def boom(*a, **k):
        raise ProviderError("openai 429")
    monkeypatch.setattr(openai_api, "available", lambda: True)
    monkeypatch.setattr(openai_api, "generate_json", boom)
    monkeypatch.setattr(gemini, "available", lambda: True)
    monkeypatch.setattr(gemini, "generate_json", lambda *a, **k: {"intent": "no", "confidence": 0.9})
    assert llm.generate_json("p", NLUResult)["intent"] == "no"


def test_llm_unavailable_without_keys():
    assert not llm.available() and llm.name() == "keywords"


def test_stt_never_sends_the_question_or_example_answers(monkeypatch):
    """Primed with "Anvaya asked: ...le li?" or an example like 'Haan, le li', gpt-4o-transcribe returned
    "Haan, le li." for pure silence/noise 6/6 times — a dose recorded that nobody confirmed."""
    p = openai_api.stt_prompt("hi")
    assert "le li" not in p.lower() and "asked" not in p.lower() and "haan" not in p.lower()
    assert "Tamil script" in openai_api.stt_prompt("ta")


def test_stt_falls_back_to_sarvam(monkeypatch):
    monkeypatch.setattr(settings, "stt_providers", "openai,sarvam")
    def boom(*a, **k):
        raise ProviderError("openai down")
    monkeypatch.setattr(openai_api, "available", lambda: True)
    monkeypatch.setattr(openai_api, "transcribe", boom)
    monkeypatch.setattr(sarvam, "available", lambda: True)
    monkeypatch.setattr(sarvam, "transcribe", lambda *a, **k: "haan")
    assert speech.stt(b"wav", "hi", [], []) == ("haan", "sarvam")




def test_defaults_are_best_per_task():
    from app.config import Settings
    f = Settings.model_fields
    assert f["stt_providers"].default == "sarvam,openai,gemini"   # Sarvam: returns nothing on noise (no invented answers)
    assert f["tts_providers"].default == "sarvam,gemini,openai"   # natural Indian voices first
    assert f["llm_providers"].default == "openai,gemini"
    assert f["gemini_tts_model"].default   # without a model Gemini would be skipped and OpenAI would be second


def test_slow_openai_stt_falls_back_to_sarvam(monkeypatch):
    import httpx
    monkeypatch.setattr(settings, "stt_providers", "openai,sarvam")
    monkeypatch.setattr(openai_api, "available", lambda: True)
    monkeypatch.setattr(sarvam, "available", lambda: True)
    monkeypatch.setattr(sarvam, "transcribe", lambda *a, **k: "haan")
    def slow(*a, **k):
        raise httpx.ReadTimeout("took too long")
    monkeypatch.setattr(httpx, "post", slow)
    assert speech.stt(b"wav", "hi", [], []) == ("haan", "sarvam")


def test_openai_only(monkeypatch):
    """`STT_PROVIDERS=openai` etc. in .env: nothing else is used even if its key is set."""
    for m in (openai_api, sarvam, gemini):
        monkeypatch.setattr(m, "available", lambda: True)
    monkeypatch.setattr(settings, "stt_providers", "openai")
    monkeypatch.setattr(settings, "tts_providers", "openai")
    monkeypatch.setattr(settings, "llm_providers", "openai")
    assert speech.stt_providers() == ["openai"] and speech.tts_provider() == "openai" and llm.name() == "openai"


def test_voices_come_from_settings(monkeypatch):
    """A voice is changed in .env only: each provider asks for the configured one."""
    import base64
    import httpx
    sent = []

    class Reply:
        status_code, text, content = 200, "", b"wav"
        def json(self):
            return {"audios": [base64.b64encode(b"wav").decode()]}

    monkeypatch.setattr(httpx, "post", lambda url, **k: sent.append(k["json"]) or Reply())
    monkeypatch.setattr(sarvam, "available", lambda: True)
    monkeypatch.setattr(settings, "sarvam_tts_voice", "ishita")
    monkeypatch.setattr(settings, "sarvam_tts_voice_ta", "ritu")
    sarvam.tts("namaste", "hi")
    sarvam.tts("vanakkam", "ta")
    assert [p["speaker"] for p in sent] == ["ishita", "ritu"]


def test_changing_a_voice_does_not_replay_the_old_recording(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "audio_dir", str(tmp_path))
    monkeypatch.setattr(settings, "tts_providers", "sarvam")
    monkeypatch.setattr(sarvam, "available", lambda: True)
    monkeypatch.setattr(sarvam, "tts", lambda *a: settings.sarvam_tts_voice.encode())
    monkeypatch.setattr(settings, "sarvam_tts_voice", "priya")
    first = speech.tts("namaste", "hi")
    monkeypatch.setattr(settings, "sarvam_tts_voice", "ishita")
    assert speech.tts("namaste", "hi") != first


def test_gemini_voice_calls_the_api_directly_with_the_configured_voice(monkeypatch):
    """The installed google-genai library sends speechConfig in a form the API rejects (400)."""
    import base64
    import io
    import wave
    import httpx
    sent = {}

    class Reply:
        status_code, text = 200, ""
        def json(self):
            data = base64.b64encode(b"\x00\x00" * 24000).decode()
            return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;rate=24000", "data": data}}]}}]}

    monkeypatch.setattr(httpx, "post", lambda url, **k: sent.update(url=url, **k) or Reply())
    monkeypatch.setattr(gemini, "tts_available", lambda: True)
    monkeypatch.setattr(settings, "gemini_tts_voice", "Aoede")
    w = wave.open(io.BytesIO(gemini.tts("namaste", "hi")))
    assert w.getframerate() == 24000 and w.getnframes() == 24000
    assert settings.gemini_tts_model in sent["url"]
    speech_config = sent["json"]["generationConfig"]["speechConfig"]
    assert speech_config["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Aoede"


def test_phone_audio_url_follows_the_voice(monkeypatch, tmp_path):
    """The /tts/ file played on phone calls must not be the recording of a previous voice."""
    import base64
    from app.services import notify
    monkeypatch.setattr(settings, "public_api_url", "https://api.example.test")
    monkeypatch.setattr(settings, "audio_dir", str(tmp_path))
    monkeypatch.setattr(speech, "tts", lambda text, lang, fmt="wav":
                        (base64.b64encode(settings.sarvam_tts_voice.encode()).decode(), "sarvam"))
    monkeypatch.setattr(settings, "sarvam_tts_voice", "priya")
    first = notify._tts_url("namaste", "hi")
    monkeypatch.setattr(settings, "sarvam_tts_voice", "ishita")
    second = notify._tts_url("namaste", "hi")
    assert second != first
    assert (tmp_path / "tts" / second.rsplit("/", 1)[1]).read_bytes() == b"ishita"
