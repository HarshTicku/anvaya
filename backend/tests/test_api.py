def test_health(client):
    assert client.get("/health").json() == {"ok": True}


from app.models import Alert, DoseEvent, Medicine, Patient
from app.seed import seed


def test_seed_idempotent(db):
    seed(db)
    seed(db)
    assert db.query(Patient).count() == 2
    assert db.query(Medicine).count() == 6


def test_patients_list(client, db):
    seed(db)
    data = client.get("/patients").json()
    assert len(data) == 2
    kamla = next(p for p in data if p["name"] == "Kamla Sharma")
    amlo = next(f for f in kamla["forecast"] if f["brand"] == "Amlodipine")
    assert amlo["low"] is True


def test_today_status_pending(client, db):
    seed(db)
    kamla = db.query(Patient).filter_by(name="Kamla Sharma").one()
    today = client.get(f"/patients/{kamla.id}").json()["today"]
    assert today and all(t["status"] == "pending" for t in today)


def test_ack_alert(client, db):
    seed(db)
    a = db.query(Alert).filter(Alert.acknowledged_at.is_(None)).first()
    r = client.post(f"/alerts/{a.id}/ack").json()
    assert r["acknowledged_at"] is not None


def test_call_flow_over_api(client, db, monkeypatch):
    # pin the clock to mid-morning: near a real slot time the scheduler would also ring the slot call
    from datetime import datetime
    from app import clock
    fixed = datetime.combine(clock.now().date(), datetime.min.time()).replace(hour=10, tzinfo=clock.now().tzinfo)
    monkeypatch.setattr(clock, "now", lambda: fixed)
    seed(db)
    kamla = db.query(Patient).filter_by(name="Kamla Sharma").one()
    r = client.post(f"/patients/{kamla.id}/ring", params={"slot": "morning"}).json()
    inc = client.get(f"/patients/{kamla.id}/incoming").json()
    assert inc["id"] == r["id"]
    t = client.post(f"/calls/{r['id']}/accept").json()["turn"]
    assert t["line"].startswith("Namaste Sharma ji")
    t = client.post(f"/calls/{r['id']}/turn", data={"text": "baad mein"}).json()
    assert t["ended"] is True


import io
import wave

from app.providers import ProviderError, gemini, sarvam


def _wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\x00\x00" * 1600)
    return buf.getvalue()


def _start(client, db):
    seed(db)
    kamla = db.query(Patient).filter_by(name="Kamla Sharma").one()
    return client.post("/calls", json={"patient_id": kamla.id, "slot": "morning"}).json()["call_id"]


def test_turn_with_audio_uses_sarvam(client, db, monkeypatch):
    monkeypatch.setattr(sarvam, "available", lambda: True)
    monkeypatch.setattr(sarvam, "transcribe", lambda *a, **k: "haan bolo")
    monkeypatch.setattr(sarvam, "tts", lambda *a, **k: _wav())
    cid = _start(client, db)
    t = client.post(f"/calls/{cid}/turn", files={"audio": ("a.wav", _wav(), "audio/wav")}).json()
    assert t["stt_provider"] == "sarvam" and t["patient_text"] == "haan bolo"
    assert t["tts_provider"] == "sarvam" and t["audio_b64"]
    assert t["step"] == "dose"


def test_stt_falls_back_to_gemini(client, db, monkeypatch):
    def boom(*a, **k):
        raise ProviderError("x")
    monkeypatch.setattr(sarvam, "available", lambda: True)
    monkeypatch.setattr(sarvam, "transcribe", boom)
    monkeypatch.setattr(sarvam, "tts", boom)
    monkeypatch.setattr(gemini, "available", lambda: True)
    monkeypatch.setattr(gemini, "transcribe", lambda *a, **k: "haan bolo")
    monkeypatch.setattr(gemini, "generate_json", boom)
    monkeypatch.setattr(gemini, "tts", boom)
    cid = _start(client, db)
    t = client.post(f"/calls/{cid}/turn", files={"audio": ("a.wav", _wav(), "audio/wav")}).json()
    assert t["stt_provider"] == "gemini"


def test_no_stt_returns_424(client, db):
    cid = _start(client, db)
    r = client.post(f"/calls/{cid}/turn", files={"audio": ("a.wav", _wav(), "audio/wav")})
    assert r.status_code == 424 and r.json()["detail"] == "no_server_stt"


def test_tts_none_when_unavailable(client, db):
    seed(db)
    kamla = db.query(Patient).filter_by(name="Kamla Sharma").one()
    t = client.post("/calls", json={"patient_id": kamla.id}).json()["turn"]
    assert t["audio_b64"] is None and t["tts_provider"] is None


def test_providers_endpoint(client):
    d = client.get("/health/providers").json()
    assert (d["stt"], d["tts"], d["nlu"]) == ([], "browser", "keywords")
    assert {"telephony", "whatsapp", "public_url", "signature_check", "twilio_fake"} <= set(d)


def test_ack_lines_per_language(client):
    for lang, first in [("hi", "Ji."), ("ta", "ம்ம்."), ("mr", "Hmm."), ("en", "Mm.")]:
        r = client.get(f"/ack/{lang}")
        assert r.status_code == 200
        items = r.json()["items"]
        assert items[0]["text"] == first and len(items) >= 2
        assert all("audio_b64" in i for i in items)  # null without TTS keys -> browser speaks the text
    assert client.get("/ack/xx").status_code == 404


def test_audio_with_no_words_is_ignored(client, db, monkeypatch):
    """A cough or fan that slipped past the browser VAD must not trigger a re-ask: keep listening."""
    monkeypatch.setattr(sarvam, "available", lambda: True)
    monkeypatch.setattr(sarvam, "tts", lambda *a, **k: _wav())
    cid = _start(client, db)
    before = client.get(f"/calls/{cid}").json()["transcript"]
    for noise in ["", "  ", ".", "…", "?"]:
        monkeypatch.setattr(sarvam, "transcribe", lambda *a, _n=noise, **k: _n)
        t = client.post(f"/calls/{cid}/turn", files={"audio": ("a.wav", _wav(), "audio/wav")}).json()
        assert t["line"] == "" and t["listen"] is True and t["ended"] is False
        assert t["step"] == "greeting" and t["audio_b64"] is None
    assert client.get(f"/calls/{cid}").json()["transcript"] == before
    # real words still go through
    monkeypatch.setattr(sarvam, "transcribe", lambda *a, **k: "haan bolo")
    t = client.post(f"/calls/{cid}/turn", files={"audio": ("a.wav", _wav(), "audio/wav")}).json()
    assert t["step"] == "dose"


def test_confirmed_speech_with_no_words_reasks(client, db, monkeypatch):
    """If the browser VAD was sure it was speech but STT returned nothing, re-ask (don't go silent)."""
    monkeypatch.setattr(sarvam, "available", lambda: True)
    monkeypatch.setattr(sarvam, "tts", lambda *a, **k: _wav())
    monkeypatch.setattr(sarvam, "transcribe", lambda *a, **k: "")
    cid = _start(client, db)
    t = client.post(f"/calls/{cid}/turn", files={"audio": ("a.wav", _wav(), "audio/wav")},
                    data={"speech_score": "0.9"}).json()
    assert t["line"].startswith("Bas haan ya na bol dijiye")
    t = client.post(f"/calls/{cid}/turn", files={"audio": ("a.wav", _wav(), "audio/wav")},
                    data={"speech_score": "0.2"}).json()
    assert t["line"] == ""
