from app.config import settings
from app.models import Patient
from app.providers import speech
from app.seed import seed
from app.services import notify, warmup


def test_health_providers_phone_flags(client, monkeypatch):
    monkeypatch.setattr(settings, "twilio_fake", False)
    monkeypatch.setattr(settings, "twilio_account_sid", None)
    monkeypatch.setattr(settings, "twilio_auth_token", None)
    monkeypatch.setattr(settings, "public_api_url", None)
    j = client.get("/health/providers").json()
    assert j["telephony"] is False and j["whatsapp"] is False
    assert j["public_url"] is None and j["signature_check"] is False and j["twilio_fake"] is False
    monkeypatch.setattr(settings, "twilio_fake", True)
    monkeypatch.setattr(settings, "twilio_auth_token", "x")
    monkeypatch.setattr(settings, "public_api_url", "https://api.example.test")
    j = client.get("/health/providers").json()
    assert j["telephony"] and j["whatsapp"] and j["signature_check"] and j["twilio_fake"]
    assert j["public_url"] == "https://api.example.test"


def test_warmup_phone_format_only_when_twilio_ready(db, monkeypatch):
    seed(db)
    monkeypatch.setattr(warmup, "SessionLocal", lambda: db)
    calls = []
    monkeypatch.setattr(speech, "tts", lambda text, lang, fmt="wav": calls.append((text, fmt)) or (None, None))
    monkeypatch.setattr(settings, "twilio_fake", False)
    monkeypatch.setattr(settings, "twilio_account_sid", None)
    warmup._run()
    assert calls and all(f == "wav" for _, f in calls)
    calls.clear()
    monkeypatch.setattr(settings, "twilio_fake", True)
    warmup._run()
    ulaw = {t for t, f in calls if f == "ulaw8k"}
    p = db.query(Patient).first()
    urgent = set(warmup.urgent_lines_for(p))
    assert ulaw and not (ulaw & urgent)
    assert any(f == "wav" and t in urgent for t, f in calls)


def test_urgent_audio_key_is_unguessable(tmp_path, monkeypatch):
    import base64, hashlib
    monkeypatch.setattr(settings, "public_api_url", "https://api.example.test")
    monkeypatch.setattr(settings, "audio_dir", str(tmp_path))
    monkeypatch.setattr(speech, "tts", lambda text, lang, fmt="wav": (base64.b64encode(b"RIFFx").decode(), "sarvam"))
    plain = hashlib.sha1("sarvam|hi|hello".encode()).hexdigest()
    u1 = notify._tts_url("hello", "hi", private=True)
    u2 = notify._tts_url("hello", "hi", private=True)
    k1 = u1.rsplit("/", 1)[1][:-4]
    assert len(k1) == 40 and k1 != plain and u1 != u2
    assert (tmp_path / "tts" / f"{k1}.wav").read_bytes() == b"RIFFx"


def test_health_warns_without_auth_token(client, monkeypatch):
    monkeypatch.setattr(settings, "twilio_fake", False)
    monkeypatch.setattr(settings, "twilio_account_sid", "ACx")
    monkeypatch.setattr(settings, "twilio_api_key_sid", "SKx")
    monkeypatch.setattr(settings, "twilio_api_key_secret", "s")
    monkeypatch.setattr(settings, "twilio_from_number", "+10000000000")
    monkeypatch.setattr(settings, "twilio_auth_token", None)
    w = client.get("/health/providers").json()["warnings"]
    assert w == ["TWILIO_AUTH_TOKEN not set: webhooks and media stream are unauthenticated"]
    monkeypatch.setattr(settings, "twilio_auth_token", "t")
    assert client.get("/health/providers").json()["warnings"] == []
