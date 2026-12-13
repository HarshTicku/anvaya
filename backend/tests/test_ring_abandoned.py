"""A browser call that was walked away from (tab closed, crash) must not block "Ring now" for 15 minutes."""
from datetime import timedelta

import pytest

from app import clock
from app.models import Call, Patient
from app.seed import seed


@pytest.fixture
def kamla(db):
    seed(db)
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


def call_in_progress(db, p, quiet_for: int, **kw) -> Call:
    """A call whose last spoken line was `quiet_for` seconds ago."""
    then = clock.now() - timedelta(seconds=quiet_for)
    c = Call(patient_id=p.id, direction="outbound", slot="morning", status="in_progress", attempt=1, state={},
             scheduled_at=then - timedelta(minutes=1), started_at=then - timedelta(minutes=1),
             transcript=[{"speaker": "anvaya", "text": "le li?", "ts": then.isoformat()}], **kw)
    db.add(c)
    db.commit()
    return c


def test_ring_now_clears_an_abandoned_browser_call(client, db, kamla):
    old = call_in_progress(db, kamla, quiet_for=120)
    rung = client.post(f"/patients/{kamla.id}/ring").json()
    assert rung["id"] != old.id and rung["status"] == "ringing"
    db.expire_all()
    assert (old.status, old.outcome) == ("completed", "hung_up")
    assert client.get(f"/patients/{kamla.id}/incoming").json()["id"] == rung["id"]


def test_ring_now_never_cuts_off_a_call_that_is_still_talking(client, db, kamla):
    live = call_in_progress(db, kamla, quiet_for=40)          # a long answer is still a live call
    assert client.post(f"/patients/{kamla.id}/ring").json()["id"] == live.id
    db.expire_all()
    assert live.status == "in_progress"


def test_ring_now_leaves_real_phone_calls_to_twilio(client, db, kamla):
    phone = call_in_progress(db, kamla, quiet_for=300, twilio_sid="CA1", channel="phone")
    assert client.post(f"/patients/{kamla.id}/ring").json()["id"] == phone.id
    db.expire_all()
    assert phone.status == "in_progress"
