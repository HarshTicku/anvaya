from datetime import timedelta

import pytest

from app import clock
from app.config import settings
from app.models import Alert, Call, Patient
from app.seed import seed
from app.services import scheduler, scheduler_loop, telephony


@pytest.fixture
def phone(db, monkeypatch):
    """Kamla on the real phone, Twilio 'configured', telephony faked at the module boundary."""
    seed(db)
    p = db.query(Patient).filter_by(name="Kamla Sharma").one()
    p.call_channel, p.phone = "phone", "+919876543210"
    db.commit()
    monkeypatch.setattr(settings, "twilio_fake", True)
    placed, hung = [], []

    def fake_place(call, to):
        placed.append((call.id, to))
        return f"CAtest{len(placed)}"

    monkeypatch.setattr(telephony, "place_call", fake_place)
    monkeypatch.setattr(telephony, "hangup", lambda sid: hung.append(sid))
    return p, placed, hung


def _at(monkeypatch, hh, mm=0):
    t = clock.now().replace(hour=hh, minute=mm, second=0, microsecond=0)
    monkeypatch.setattr(clock, "now", lambda: t)
    return t


def test_due_slot_places_one_twilio_call(db, monkeypatch, phone):
    p, placed, _ = phone
    _at(monkeypatch, 8, 1)
    scheduler_loop.tick(db)
    scheduler_loop.tick(db)
    assert len(placed) == 1 and placed[0][1] == "+919876543210"
    c = db.query(Call).filter_by(patient_id=p.id, status="ringing").one()
    assert c.twilio_sid == "CAtest1" and c.channel == "phone" and c.status == "ringing"


def test_no_phone_number_is_a_miss_with_alert(db, monkeypatch, phone):
    p, placed, _ = phone
    p.phone = ""
    db.commit()
    _at(monkeypatch, 8, 1)
    scheduler_loop.tick(db)
    assert placed == []
    c = db.query(Call).filter_by(patient_id=p.id, status="missed").one()
    assert c.outcome == "no_phone"
    a = db.query(Alert).filter_by(patient_id=p.id, type="no_phone").one()
    assert a.priority == "high" and "Phone number missing for Kamla Sharma" in a.message


def test_nothing_is_dialled_during_a_live_call(db, monkeypatch, phone):
    p, placed, _ = phone
    t = _at(monkeypatch, 8, 30)
    db.add(Call(patient_id=p.id, direction="outbound", slot="morning", status="in_progress", attempt=1,
                scheduled_at=t - timedelta(minutes=1), started_at=t - timedelta(minutes=1), state={}, transcript=[],
                twilio_sid="CAlive", channel="phone"))
    db.add(Call(patient_id=p.id, direction="outbound", slot="morning", status="scheduled", attempt=2,
                scheduled_at=t - timedelta(minutes=1), state={}, transcript=[]))
    db.commit()
    scheduler_loop.tick(db)
    assert placed == []
    assert db.query(Call).filter_by(patient_id=p.id, status="ringing").count() == 0
    assert scheduler.has_live_call(db, p)


def test_stale_phone_call_closed_not_redialled(db, monkeypatch, phone):
    p, placed, _ = phone
    t = _at(monkeypatch, 8, 10)
    c = Call(patient_id=p.id, direction="outbound", slot="morning", status="ringing", attempt=1,
             scheduled_at=t - timedelta(minutes=6), state={}, transcript=[], twilio_sid="CAold", channel="phone")
    db.add(c)
    db.commit()
    scheduler_loop.tick(db)
    db.refresh(c)
    assert c.status == "missed" and placed == []
    assert db.query(Call).filter_by(status="ringing").count() == 0


def test_rearming_a_slot_rings_again_today(client, db, monkeypatch):
    seed(db)
    p = db.query(Patient).filter_by(name="Kamla Sharma").one()
    t = _at(monkeypatch, 19, 0)
    db.add(Call(patient_id=p.id, direction="outbound", slot="evening", status="completed", attempt=1,
                scheduled_at=t - timedelta(minutes=30), ended_at=t - timedelta(minutes=20), state={}, transcript=[]))
    db.commit()
    scheduler.ensure_due_calls(db, p)  # browser patient: the page drives this via /incoming
    assert db.query(Call).filter_by(status="ringing").count() == 0
    new_time = (t + timedelta(minutes=1)).strftime("%H:%M")
    times = dict(p.call_times, evening=new_time)
    r = client.patch(f"/patients/{p.id}", json={"call_times": times})
    assert r.status_code == 200
    _at(monkeypatch, 19, 1)
    scheduler.ensure_due_calls(db, p)
    rung = db.query(Call).filter_by(patient_id=p.id, status="ringing").all()
    assert len(rung) == 1 and rung[0].slot == "evening"


def test_phone_patient_not_offered_to_browser(client, db, monkeypatch, phone):
    p, _, _ = phone
    _at(monkeypatch, 8, 1)
    db.add(Call(patient_id=p.id, direction="outbound", slot="morning", status="ringing", attempt=1,
                scheduled_at=clock.now(), state={}, transcript=[]))
    db.commit()
    assert client.get(f"/patients/{p.id}/incoming").json() is None


def test_patch_phone_channel_needs_a_valid_number(client, db):
    seed(db)
    p = db.query(Patient).filter_by(name="Kamla Sharma").one()
    r = client.patch(f"/patients/{p.id}", json={"call_channel": "phone", "phone": "98765"})
    assert r.status_code == 422
    r = client.patch(f"/patients/{p.id}", json={"call_channel": "phone", "phone": "+919876543210"})
    assert r.status_code == 200 and r.json()["call_channel"] == "phone"


def test_switching_channel_hangs_up_twilio_call(client, db, monkeypatch, phone):
    p, _, hung = phone
    t = _at(monkeypatch, 8, 5)
    c = Call(patient_id=p.id, direction="outbound", slot="morning", status="in_progress", attempt=1,
             scheduled_at=t, started_at=t, state={}, transcript=[], twilio_sid="CAx", channel="phone")
    db.add(c)
    db.commit()
    assert client.patch(f"/patients/{p.id}", json={"call_channel": "browser"}).status_code == 200
    db.refresh(c)
    assert hung == ["CAx"] and c.status == "completed" and c.outcome == "switched_channel"


# ---------- review fixes ----------

def _call(db, p, **kw):
    base = dict(patient_id=p.id, direction="outbound", slot="morning", attempt=1, state={}, transcript=[])
    c = Call(**{**base, **kw})
    db.add(c)
    db.commit()
    return c


def test_abandoned_browser_call_does_not_block_and_is_closed(db, monkeypatch, phone):
    p, placed, _ = phone
    t = _at(monkeypatch, 8, 30)
    old = _call(db, p, status="in_progress", scheduled_at=t - timedelta(minutes=20), started_at=t - timedelta(minutes=20),
                channel="browser")
    assert not scheduler.has_live_call(db, p)
    fresh = _call(db, p, slot="evening", status="in_progress", scheduled_at=t, started_at=t - timedelta(minutes=2))
    assert scheduler.has_live_call(db, p)
    fresh.status = "completed"
    db.commit()
    scheduler_loop.close_stale_phone_calls(db, p)
    db.refresh(old)
    assert old.status == "completed" and old.outcome == "dropped"


def test_ring_during_a_live_call_does_not_dial(client, db, monkeypatch, phone):
    p, placed, _ = phone
    t = _at(monkeypatch, 12, 0)
    live = _call(db, p, status="in_progress", scheduled_at=t, started_at=t, twilio_sid="CAlive", channel="phone")
    r = client.post(f"/patients/{p.id}/ring")
    assert r.status_code == 200 and r.json()["id"] == live.id
    assert placed == [] and db.query(Call).filter_by(patient_id=p.id, status="ringing").count() == 0


def test_duplicate_ringing_calls_dial_once(db, monkeypatch, phone):
    p, placed, _ = phone
    t = _at(monkeypatch, 8, 1)
    a = _call(db, p, status="ringing", scheduled_at=t)
    b = _call(db, p, status="ringing", scheduled_at=t)
    scheduler_loop.tick(db)
    assert len(placed) == 1
    db.refresh(a), db.refresh(b)
    assert a.twilio_sid and b.status == "completed" and b.outcome == "superseded"
    # even if dialling the second one directly: refused while the first is live
    c = _call(db, p, status="ringing", scheduled_at=t)
    assert scheduler.place_phone_call(db, p, c) is False and len(placed) == 1


def test_tick_ignores_browser_patients(db, monkeypatch, phone):
    p, placed, _ = phone
    p.call_channel = "browser"
    db.commit()
    _at(monkeypatch, 8, 1)
    scheduler_loop.tick(db)
    assert placed == [] and db.query(Call).filter_by(patient_id=p.id, status="ringing").count() == 0


def test_no_phone_gives_one_alert_and_no_retry(db, monkeypatch, phone):
    p, placed, _ = phone
    p.phone = ""
    db.commit()
    _at(monkeypatch, 8, 1)
    scheduler_loop.tick(db)
    assert db.query(Alert).filter_by(patient_id=p.id, type="no_phone").count() == 1
    assert db.query(Call).filter_by(patient_id=p.id, status="scheduled").count() == 0
    scheduler_loop.tick(db)
    assert db.query(Alert).filter_by(patient_id=p.id, type="no_phone").count() == 1


def test_rearm_cancels_pending_retries(client, db, monkeypatch):
    seed(db)
    p = db.query(Patient).filter_by(name="Kamla Sharma").one()
    t = _at(monkeypatch, 19, 0)
    retry = _call(db, p, slot="evening", status="scheduled", attempt=2, scheduled_at=t + timedelta(minutes=15))
    new_time = (t + timedelta(minutes=30)).strftime("%H:%M")
    assert client.patch(f"/patients/{p.id}", json={"call_times": dict(p.call_times, evening=new_time)}).status_code == 200
    assert db.query(Call).filter_by(id=retry.id).count() == 0


def test_patch_rejects_bad_call_times_and_clears_phone(client, db):
    seed(db)
    p = db.query(Patient).filter_by(name="Kamla Sharma").one()
    for bad in ("25:00", "8:5", "abc", "12:60"):
        r = client.patch(f"/patients/{p.id}", json={"call_times": {"morning": bad}})
        assert r.status_code == 422, bad
    assert client.patch(f"/patients/{p.id}", json={"call_times": {"morning": "07:30"}}).status_code == 200
    assert client.patch(f"/patients/{p.id}", json={"phone": ""}).json()["phone"] == ""
    assert client.patch(f"/patients/{p.id}", json={"call_channel": "phone"}).status_code == 422


def test_ring_refused_within_90s_of_a_phone_call(client, db, monkeypatch, phone):
    p, placed, _ = phone
    t = _at(monkeypatch, 12, 0)
    _call(db, p, status="completed", scheduled_at=t - timedelta(seconds=30), twilio_sid="CAold", channel="phone")
    r = client.post(f"/patients/{p.id}/ring")
    assert r.status_code == 429 and "90 seconds" in r.json()["detail"] and placed == []
    _at(monkeypatch, 12, 5)
    assert client.post(f"/patients/{p.id}/ring").status_code == 200 and len(placed) == 1


def test_daily_dial_cap_stops_dialling_without_retry(db, monkeypatch, phone):
    p, placed, _ = phone
    t = _at(monkeypatch, 12, 0)
    for i in range(scheduler.DAILY_DIAL_CAP):
        _call(db, p, status="completed", scheduled_at=t - timedelta(minutes=5), twilio_sid=f"CA{i}", channel="phone")
    c = _call(db, p, status="ringing", scheduled_at=t)
    assert scheduler.place_phone_call(db, p, c) is False
    db.refresh(c)
    assert placed == [] and c.status == "missed" and c.outcome == "dial_cap"
    assert db.query(Call).filter(Call.patient_id == p.id, Call.status == "scheduled").count() == 0


def test_start_needs_twilio(monkeypatch):
    import asyncio
    monkeypatch.setattr(settings, "twilio_fake", False)
    monkeypatch.setattr(settings, "twilio_account_sid", None)
    monkeypatch.setattr(settings, "database_url", "sqlite:///x.db")
    monkeypatch.setattr(scheduler_loop, "_task", None)

    async def go():
        scheduler_loop.start(None)
        return scheduler_loop._task
    assert asyncio.run(go()) is None


def _retry(db, p, at, slot="evening", attempt=2):
    c = Call(patient_id=p.id, direction="outbound", slot=slot, status="scheduled", scheduled_at=at, attempt=attempt)
    db.add(c)
    db.commit()
    return c


def test_retry_from_yesterday_expires_and_is_not_dialled(db, monkeypatch, phone):
    # deploy at midnight found yesterday's 20:29 evening retry: it must not ring the patient now
    p, placed, _ = phone
    now = _at(monkeypatch, 12)
    c = _retry(db, p, now - timedelta(days=1) + timedelta(hours=8, minutes=29))
    scheduler_loop.tick(db)
    db.refresh(c)
    assert (c.status, c.outcome) == ("completed", "expired")
    assert all(cid != c.id for cid, _ in placed)


def test_retry_overdue_more_than_an_hour_expires(db, monkeypatch, phone):
    p, placed, _ = phone
    now = _at(monkeypatch, 12)
    c = _retry(db, p, now - timedelta(minutes=90))
    scheduler_loop.tick(db)
    db.refresh(c)
    assert (c.status, c.outcome) == ("completed", "expired")
    assert all(cid != c.id for cid, _ in placed)


def test_retry_just_due_still_rings(db, monkeypatch, phone):
    p, placed, _ = phone
    now = _at(monkeypatch, 12)
    c = _retry(db, p, now - timedelta(minutes=5))
    scheduler_loop.tick(db)
    db.refresh(c)
    assert c.status == "ringing" and any(cid == c.id for cid, _ in placed)


def test_next_call_ignores_a_stale_retry(db, monkeypatch, phone):
    p, _, _ = phone
    now = _at(monkeypatch, 12)
    _retry(db, p, now - timedelta(days=8))
    nxt = scheduler.next_call(db, p)
    assert nxt["kind"] == "scheduled" and nxt["at"] > now
