from app.config import settings
from app.models import Call, Patient
from app.seed import seed


def _call(db, status):
    seed(db)
    p = db.query(Patient).first()
    c = Call(patient_id=p.id, direction="outbound", slot="morning", status=status, attempt=1, state={}, transcript=[])
    db.add(c)
    db.commit()
    return c


def _post(client, call, status):
    return client.post(f"/twilio/status?call_id={call.id}", data={"CallStatus": status})


def test_no_answer_registers_one_miss_and_a_retry(client, db):
    c = _call(db, "ringing")
    assert _post(client, c, "no-answer").status_code == 200
    assert _post(client, c, "no-answer").status_code == 200
    db.refresh(c)
    assert c.status == "missed" and c.outcome == "no-answer"
    retries = db.query(Call).filter(Call.patient_id == c.patient_id, Call.status == "scheduled",
                                    Call.slot == "morning", Call.attempt == 2).count()
    assert retries == 1


def test_no_answer_after_answer_is_ignored(client, db):
    c = _call(db, "in_progress")
    _post(client, c, "no-answer")
    db.refresh(c)
    assert c.status == "in_progress"


def test_completed_while_live_is_hung_up(client, db):
    c = _call(db, "in_progress")
    _post(client, c, "completed")
    db.refresh(c)
    assert c.status == "completed" and c.outcome == "hung_up"


def test_voice_returns_stream_twiml_with_call_id(client, db, monkeypatch):
    monkeypatch.setattr(settings, "public_api_url", "https://abc.example.com")
    c = _call(db, "ringing")
    r = client.post(f"/twilio/voice?call_id={c.id}")
    assert r.status_code == 200
    assert "xml" in r.headers["content-type"]
    assert '<Stream url="wss://abc.example.com/twilio/stream"' in r.text
    assert f'<Parameter name="call_id" value="{c.id}"' in r.text


def test_bad_signature_rejected_when_token_set(client, db, monkeypatch):
    monkeypatch.setattr(settings, "twilio_auth_token", "secret")
    monkeypatch.setattr(settings, "public_api_url", "https://abc.example.com")
    c = _call(db, "ringing")
    r = client.post(f"/twilio/status?call_id={c.id}", data={"CallStatus": "no-answer"},
                    headers={"X-Twilio-Signature": "bad"})
    assert r.status_code == 403
    db.refresh(c)
    assert c.status == "ringing"
    # a correct signature is accepted
    from twilio.request_validator import RequestValidator
    url = f"https://abc.example.com/twilio/status?call_id={c.id}"
    sig = RequestValidator("secret").compute_signature(url, {"CallStatus": "no-answer"})
    r = client.post(f"/twilio/status?call_id={c.id}", data={"CallStatus": "no-answer"},
                    headers={"X-Twilio-Signature": sig})
    assert r.status_code == 200


def test_completed_while_ringing_is_a_no_stream_miss(client, db):
    c = _call(db, "ringing")
    assert _post(client, c, "completed").status_code == 200
    assert _post(client, c, "completed").status_code == 200  # duplicate callback: no-op
    db.refresh(c)
    assert c.status == "missed" and c.outcome == "no_stream"
    assert db.query(Call).filter(Call.patient_id == c.patient_id, Call.status == "scheduled",
                                 Call.slot == "morning", Call.attempt == 2).count() == 1
