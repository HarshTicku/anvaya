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


def test_seeded_alerts_are_marked_notified(db):
    seed(db)
    alerts = db.query(Alert).all()
    assert alerts and all(a.notified_at is not None and a.notify_log == [] for a in alerts)


def test_old_alert_is_never_delivered(db, fake):
    a = _alert(db)
    a.created_at = clock.now() - timedelta(minutes=11)
    db.commit()
    notify.deliver(db, a)
    assert fake["wa"] == [] and fake["calls"] == []


def test_delay_then_reread_skips_alert_deleted_meanwhile(db, fake, monkeypatch):
    a = _alert(db)
    aid = a.id
    slept = []
    monkeypatch.setattr(notify, "NOTIFY_DELAY_S", 3.0)
    monkeypatch.setattr(notify.time, "sleep", lambda s: (slept.append(s), db.delete(db.get(Alert, aid)), db.commit()))
    monkeypatch.setattr(notify, "INLINE", False)
    notify._run(aid, db.get_bind(), notify.NOTIFY_DELAY_S)
    assert slept == [3.0] and fake["wa"] == [] and fake["calls"] == []


def test_two_processes_with_the_same_alert_send_once(db, fake):
    """Each loaded the alert before either sent it (two workers, an overlapping deploy): the database claim
    lets only one of them call and message the family."""
    from sqlalchemy.orm import Session
    a = _alert(db)
    with Session(bind=db.get_bind(), expire_on_commit=False) as s1, \
            Session(bind=db.get_bind(), expire_on_commit=False) as s2:
        a1, a2 = s1.get(Alert, a.id), s2.get(Alert, a.id)
        assert a1.notified_at is None and a2.notified_at is None
        notify.deliver(s1, a1)
        notify.deliver(s2, a2)
    assert len(fake["wa"]) == 1 and len(fake["calls"]) == 1


def test_an_alert_nobody_was_told_about_stays_unclaimed(db, fake):
    a = _alert(db, priority="normal", message="Patient mentioned a cough")
    cg = db.query(Patient).first().caregivers[0]
    cg.alert_prefs = {"daily_summary": False, "priority": True}
    db.commit()
    notify.deliver(db, a)
    db.refresh(a)
    assert a.notified_at is None and fake["wa"] == []


def test_requeue_after_restart_picks_only_recent_undelivered_alerts(db, fake, monkeypatch):
    queued = []
    monkeypatch.setattr(notify, "alert_created", lambda alert_id, bind: queued.append(alert_id))
    fresh = _alert(db)
    old = Alert(patient_id=fresh.patient_id, priority="red", type="red_flag", message="RED FLAG: fainting.",
                created_at=clock.now() - timedelta(hours=1))
    done = Alert(patient_id=fresh.patient_id, priority="red", type="red_flag", message="RED FLAG: fainting.",
                 created_at=clock.now(), notified_at=clock.now())
    db.add_all([old, done])
    db.commit()
    queued.clear()  # the commits above queued them too (the normal path); only the re-queue counts here
    notify.requeue_undelivered(db.get_bind())
    assert fresh.id in queued and old.id not in queued and done.id not in queued
