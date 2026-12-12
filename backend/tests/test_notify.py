from datetime import timedelta

import pytest

from app import clock
from app.config import settings
from app.models import Alert, Patient
from app.seed import seed
from app.services import notify, telephony


_real_alert_created = notify.alert_created


@pytest.fixture
def fake(monkeypatch):
    """Twilio configured, but telephony replaced by recorders (no network)."""
    sent = {"wa": [], "calls": []}
    monkeypatch.setattr(settings, "twilio_fake", True)
    monkeypatch.setattr(settings, "public_api_url", "https://api.example.test")
    monkeypatch.setattr(telephony, "send_whatsapp", lambda to, body: sent["wa"].append((to, body)) or "SM1")
    monkeypatch.setattr(notify, "alert_created", lambda *a: None)  # tests call deliver() themselves
    monkeypatch.setattr(telephony, "play_call", lambda to, twiml: sent["calls"].append((to, twiml)) or "CA1")
    return sent


def _alert(db, priority="red", message='RED FLAG: chest pain. Patient said: "seene mein dard"'):
    seed(db)
    p = db.query(Patient).first()
    a = Alert(patient_id=p.id, priority=priority, type="red_flag", message=message, created_at=clock.now())
    db.add(a)
    db.commit()
    return a


def test_red_alert_sends_whatsapp_and_one_call(db, fake):
    a = _alert(db)
    notify.deliver(db, a)
    assert len(fake["wa"]) == 1 and fake["wa"][0][0] == "+919822000011"
    assert fake["wa"][0][1].startswith("[URGENT] Kamla Sharma: ") and fake["wa"][0][1].endswith("— Anvaya")
    assert len(fake["calls"]) == 1
    assert fake["calls"][0][1].count("<Say") == 2  # no TTS provider in tests: spoken-text fallback
    db.refresh(a)
    assert a.notified_at is not None
    assert [(e["channel"], e["status"], e["name"]) for e in a.notify_log] == [
        ("whatsapp", "sent", "Rohan Sharma"), ("call", "sent", "Rohan Sharma")]


def test_same_alert_never_sent_twice(db, fake):
    a = _alert(db)
    notify.deliver(db, a)
    notify.deliver(db, a)
    assert len(fake["wa"]) == 1 and len(fake["calls"]) == 1


def test_second_red_within_10_min_no_second_call(db, fake):
    a = _alert(db)
    notify.deliver(db, a)
    b = Alert(patient_id=a.patient_id, priority="red", type="red_flag", message="RED FLAG: fainting.",
              created_at=clock.now() + timedelta(minutes=3))
    db.add(b)
    db.commit()
    notify.deliver(db, b)
    assert len(fake["wa"]) == 2 and len(fake["calls"]) == 1
    assert [e["channel"] for e in b.notify_log] == ["whatsapp"]


def test_missing_twilio_settings_noop(db, monkeypatch):
    monkeypatch.setattr(settings, "twilio_fake", False)
    monkeypatch.setattr(settings, "twilio_account_sid", None)
    a = _alert(db)
    notify.deliver(db, a)
    db.refresh(a)
    assert a.notify_log == [] and a.notified_at is None


def test_prefs_decide_whatsapp(db, fake):
    a = _alert(db, priority="normal", message="Patient mentioned a cough")
    cg = db.query(Patient).first().caregivers[0]
    cg.alert_prefs = {"daily_summary": False, "priority": True}
    db.commit()
    notify.deliver(db, a)
    assert fake["wa"] == [] and fake["calls"] == []


def test_urgent_twiml_plays_cached_tts(db, fake, monkeypatch, tmp_path):
    import base64
    monkeypatch.setattr(settings, "audio_dir", str(tmp_path))
    monkeypatch.setattr(notify.speech, "tts", lambda text, lang, fmt="wav": (base64.b64encode(b"RIFF").decode(), "sarvam"))
    a = _alert(db)
    notify.deliver(db, a)
    twiml = fake["calls"][0][1]
    assert twiml.count("<Play>https://api.example.test/tts/") == 2 and "<Pause" in twiml
    key = twiml.split("/tts/")[1].split(".wav")[0]
    assert len(key) == 40 and (tmp_path / "tts" / f"{key}.wav").exists()


def test_commit_of_new_alert_triggers_delivery(db, fake, monkeypatch):
    seed(db)
    monkeypatch.setattr(notify, "INLINE", True)
    monkeypatch.setattr(notify, "alert_created", _real_alert_created)
    p = db.query(Patient).first()
    db.add(Alert(patient_id=p.id, priority="red", type="red_flag", message="RED FLAG: fainting.", created_at=clock.now()))
    db.flush()
    assert fake["wa"] == []          # not before commit
    db.commit()
    assert len(fake["wa"]) == 1 and len(fake["calls"]) == 1


def test_rolled_back_alert_is_not_delivered(db, fake, monkeypatch):
    seed(db)
    monkeypatch.setattr(notify, "INLINE", True)
    monkeypatch.setattr(notify, "alert_created", _real_alert_created)
    p = db.query(Patient).first()
    db.add(Alert(patient_id=p.id, priority="red", type="red_flag", message="x", created_at=clock.now()))
    db.flush()
    db.rollback()
    db.commit()
    assert fake["wa"] == []


def test_tts_file_route(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "audio_dir", str(tmp_path))
    (tmp_path / "tts").mkdir()
    key = "a" * 40
    (tmp_path / "tts" / f"{key}.wav").write_bytes(b"RIFFxxxx")
    r = client.get(f"/tts/{key}.wav")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content == b"RIFFxxxx"
    assert client.get(f"/tts/{'b' * 40}.wav").status_code == 404
    assert client.get("/tts/..%2Fsecret.wav").status_code == 404
    assert client.get("/tts/ABC.wav").status_code == 404
