from app import clock
from app.models import Alert, Call, Patient
from app.seed import seed


def test_live_404(client):
    assert client.get("/patients/999/live").status_code == 404


def test_live_idle_and_active(client, db):
    seed(db)
    p = db.query(Patient).filter_by(name="Kamla Sharma").one()
    d = client.get(f"/patients/{p.id}/live").json()
    assert d["patient"]["name"] == "Kamla Sharma" and d["alert"] is None
    assert d["next_call"] is not None and isinstance(d["meds"], list)
    c = Call(patient_id=p.id, status="in_progress", slot="morning", scheduled_at=clock.now(), state={"cur": {"step": "dose"}},
             transcript=[{"speaker": "anvaya", "text": f"l{i}", "text_en": "x"} for i in range(8)])
    db.add(c)
    db.add(Alert(patient_id=p.id, priority="red", type="x", message="m", created_at=clock.now(),
                 notify_log=[{"channel": "whatsapp", "to": "r", "status": "sent"}]))
    db.commit()
    d = client.get(f"/patients/{p.id}/live").json()
    assert d["call"]["status"] == "in_progress" and d["call"]["step"] == "dose" and d["call"]["channel"] == "browser"
    assert len(d["lines"]) == 6 and d["alert"]["notify_log"][0]["channel"] == "whatsapp"
