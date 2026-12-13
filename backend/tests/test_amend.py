"""Patient paused mid-sentence, Anvaya started processing, then they kept talking: the phone resends the whole
sentence with amend=true and the server undoes the first half's effects before handling the full sentence."""
from app import clock
from tests.conftest import evenings_only
from app.models import Alert, Call, DoseEvent, Medicine, Patient, Symptom
from app.seed import seed


def _start(client, db, slot="morning"):
    seed(db)
    k = db.query(Patient).filter_by(name="Kamla Sharma").one()
    cid = client.post("/calls", json={"patient_id": k.id, "slot": slot}).json()["call_id"]
    return k, cid


def say(client, cid, text, amend=False):
    data = {"text": text, "stt_provider": "browser"}
    if amend:
        data["amend"] = "true"
    return client.post(f"/calls/{cid}/turn", data=data).json()


def med(db, k, brand):
    return db.query(Medicine).filter_by(patient_id=k.id, brand=brand).one()


def test_amend_replaces_the_half_sentence(client, db):
    k, cid = _start(client, db)
    say(client, cid, "haan bolo")
    say(client, cid, "haan le li")                       # Metformin taken
    first = say(client, cid, "nahi li")                   # paused here... (Amlodipine missed -> "Kyun reh gayi?")
    assert "Kyun reh gayi" in first["line"]
    full = say(client, cid, "nahi li, khatam ho gayi thi", amend=True)
    assert "Kyun reh gayi" not in full["line"] and "Thyroxine" in full["line"]
    am = med(db, k, "Amlodipine")
    ev = db.query(DoseEvent).filter_by(medicine_id=am.id, date=clock.now().date(), slot="morning").one()
    assert ev.status == "missed" and ev.reason == "ran_out"
    tr = client.get(f"/calls/{cid}").json()["transcript"]
    assert [t["text"] for t in tr if t["speaker"] == "patient"] == ["haan bolo", "haan le li", "nahi li, khatam ho gayi thi"]


def test_amend_restores_stock_and_removes_records_of_the_first_half(client, db):
    k, cid = _start(client, db)
    say(client, cid, "haan bolo")
    before = med(db, k, "Metformin").stock
    say(client, cid, "haan le li par ghutne mein dard hai")   # taken (stock -1) + knee pain noted + alert
    assert med(db, k, "Metformin").stock == before - 1
    assert db.query(Symptom).filter_by(call_id=cid).count() == 1
    say(client, cid, "nahi li", amend=True)                    # the full sentence turned out different
    db.expire_all()
    assert med(db, k, "Metformin").stock == before
    assert db.query(Symptom).filter_by(call_id=cid).count() == 0
    assert db.query(Alert).filter_by(call_id=cid, type="concern").count() == 0
    m = med(db, k, "Metformin")
    assert db.query(DoseEvent).filter_by(medicine_id=m.id, date=clock.now().date(), slot="morning").one().status == "missed"


def test_amend_reopens_a_call_the_first_half_ended(client, db):
    k, cid = _start(client, db, slot="evening")
    evenings_only(db, k)
    for a in ["haan bolo", "haan le li", "theek"]:
        say(client, cid, a)
    end = say(client, cid, "theek")                       # last answer -> goodbye, call completed
    assert end["ended"]
    t = say(client, cid, "theek, par aaj pet mein dard hai", amend=True)
    assert t["ended"] and db.get(Call, cid).status == "completed"
    assert db.query(Symptom).filter_by(call_id=cid, name="stomach_pain").count() == 1


def test_amend_without_a_previous_turn_is_just_a_turn(client, db):
    k, cid = _start(client, db)
    t = say(client, cid, "haan bolo", amend=True)
    assert "Metformin" in t["line"]


def test_amend_removes_a_pill_count_and_its_alert(client, db):
    from app.models import StockCheck
    k, cid = _start(client, db)
    for a in ["haan bolo", "haan le li", "haan le li", "haan le li", "theek", "theek", "das"]:
        say(client, cid, a)
    say(client, cid, "haan")                                  # confirms 10 (3 expected): count saved + family alert
    assert db.query(StockCheck).filter_by(call_id=cid).count() == 1
    assert db.query(Alert).filter_by(call_id=cid, type="pill_count").count() == 1
    t = say(client, cid, "nahi", amend=True)                  # full sentence: "no", the count was wrong
    db.expire_all()
    assert "Kitni goliyan" in t["line"]                       # asked again, nothing kept from the first half
    assert db.query(StockCheck).filter_by(call_id=cid).count() == 0
    assert db.query(Alert).filter_by(call_id=cid, type="pill_count").count() == 0
