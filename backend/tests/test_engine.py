import pytest

from app.engine.call_engine import CallEngine
from app.models import Alert, Call, DoseEvent, Medicine, Patient, Symptom
from app.seed import seed
from tests.conftest import evenings_only
from app import clock


@pytest.fixture
def kamla(db):
    seed(db)
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


def new_call(db, patient, slot="morning", direction="outbound"):
    c = Call(patient_id=patient.id, direction=direction, slot=slot, status="ringing", attempt=1, state={}, transcript=[])
    db.add(c)
    db.commit()
    return c


def run(db, call, answers):
    eng = CallEngine(db, call)
    turns = [eng.start()]
    for a in answers:
        assert not turns[-1].ended, f"ended early before {a!r}: {turns[-1].line}"
        turns.append(eng.handle(a))
    return turns


def med(db, p, brand):
    return db.query(Medicine).filter_by(patient_id=p.id, brand=brand).one()


def event(db, m):
    return db.query(DoseEvent).filter_by(medicine_id=m.id, date=clock.now().date(), slot="morning").one_or_none()


def test_happy_path(db, kamla):
    call = new_call(db, kamla)
    turns = run(db, call, ["haan bolo", "haan le li", "nahi li", "chakkar aata hai isse", "do din se",
                           "haan le li", "theek", "theek"])
    assert turns[0].line.startswith("Namaste Sharma ji, main Anvaya. Subah")
    assert turns[1].line == "Metformin, safed gol goli, le li?"
    assert "Kyun reh gayi" in turns[3].line
    assert turns[4].line.endswith("Yeh kab se ho raha hai?")          # acknowledged first, never cold
    assert turns[-1].ended and "Shaam 8 baje phir baat karenge" in turns[-1].line   # no read-back, a real goodbye
    assert call.outcome == "completed"
    assert event(db, med(db, kamla, "Metformin")).status == "taken"
    am = event(db, med(db, kamla, "Amlodipine"))
    assert am.status == "missed" and am.reason == "side_effect"
    assert event(db, med(db, kamla, "Thyroxine")).status == "taken"
    assert db.query(Symptom).filter_by(call_id=call.id, kind="side_effect").count() == 1


def test_baad_mein(db, kamla):
    call = new_call(db, kamla)
    turns = run(db, call, ["baad mein"])
    assert turns[-1].ended and call.outcome == "later"
    assert db.query(Call).filter_by(patient_id=kamla.id, status="scheduled").count() == 1


def test_red_flag_ends_call(db, kamla):
    call = new_call(db, kamla)
    turns = run(db, call, ["haan bolo", "seene mein dard hai", "haan"])   # confirmed, then ends
    assert turns[-1].ended
    assert turns[-1].line == "Yeh zaroori hai. Main abhi aapke bete ko bata rahi hoon. Takleef badhe toh 108 par call karein."
    assert db.query(Alert).filter_by(call_id=call.id, priority="red").count() == 1
    assert call.outcome == "red_flag"


def test_sugar_reading_red_flag(db, kamla):
    call = new_call(db, kamla)
    turns = run(db, call, ["haan bolo", "haan le li, aaj sugar 320 aaya", "haan"])
    assert turns[-1].ended and call.outcome == "red_flag"


def test_low_confidence_reask_then_unclear(db, kamla):
    call = new_call(db, kamla)
    turns = run(db, call, ["haan bolo", "hmm", "hmm"])
    assert turns[2].line == "Metformin, safed gol goli — li ya nahi?"
    assert event(db, med(db, kamla, "Metformin")).status == "unclear"
    assert db.query(Alert).filter_by(call_id=call.id, type="unclear").count() == 1
    assert "Amlodipine" in turns[3].line


def test_empty_transcript_is_low_confidence(db, kamla):
    call = new_call(db, kamla)
    turns = run(db, call, ["haan bolo", "   "])
    assert turns[-1].line == "Metformin, safed gol goli — li ya nahi?"
    assert not turns[-1].ended


def test_silence_twice_schedules_retry(db, kamla):
    call = new_call(db, kamla)
    eng = CallEngine(db, call)
    eng.start()
    t1 = eng.handle(None, event="silence")
    assert "Aawaz aa rahi hai?" in t1.line and not t1.ended
    t2 = eng.handle(None, event="silence")
    assert t2.ended
    assert db.query(Call).filter_by(patient_id=kamla.id, status="scheduled").count() == 1


def test_noisy(db, kamla):
    call = new_call(db, kamla)
    eng = CallEngine(db, call)
    eng.start()
    assert eng.handle(None, event="noisy").line.startswith("Aawaz saaf nahi aa rahi.")


def test_correction_overwrites(db, kamla):
    call = new_call(db, kamla)
    turns = run(db, call, ["haan bolo", "haan le li", "nahi nahi, metformin nahi li"])
    assert event(db, med(db, kamla, "Metformin")).status == "missed"
    assert "Metformin, safed gol goli — nahi li" in turns[-1].line
    assert "Amlodipine" in turns[-1].line


def test_no_due_meds_skips_to_wellbeing(db, kamla):
    m = med(db, kamla, "Metformin")
    m.active = False
    db.commit()
    evenings_only(db, kamla)
    call = new_call(db, kamla, slot="evening")
    turns = run(db, call, ["haan bolo"])
    assert turns[-1].step == "wellbeing_sleep"


def test_inbound_concern_recorded(db, kamla):
    call = new_call(db, kamla, slot=None, direction="inbound")
    turns = run(db, call, ["ghutne mein dard hai", "nahi"])
    assert turns[-1].ended
    assert db.query(Symptom).filter_by(call_id=call.id, kind="concern").count() == 1


def test_pending_schedules_recheck(db, kamla):
    call = new_call(db, kamla)
    run(db, call, ["haan bolo", "abhi leta hoon"])
    assert event(db, med(db, kamla, "Metformin")).status == "pending"
    assert db.query(Call).filter_by(patient_id=kamla.id, status="scheduled").count() == 1


def test_warmup_lines_match_engine_output(db, kamla):
    """Warm-up must produce exactly the strings the engine speaks, or the cache never hits."""
    from app.services.warmup import lines_for
    call = new_call(db, kamla)
    turns = run(db, call, ["haan bolo", "haan le li", "nahi li"])
    warm = set(lines_for(kamla))
    assert turns[0].line in warm and turns[1].line in warm and turns[3].line in warm


# --- conversation clarity for elderly patients (from a real confusing test call) -------------------
def test_evening_call_never_asks_stock_of_a_morning_medicine(db, kamla):
    call = new_call(db, kamla, slot="evening")          # evening = Metformin only; Amlodipine (morning) is low
    turns = run(db, call, ["haan bolo", "haan le li"])
    assert not any("Amlodipine" in t.line for t in turns)
    assert turns[-1].ended


def test_call_never_asks_how_many_tablets_are_left(db, kamla):
    call = new_call(db, kamla)          # Amlodipine is low on stock in the seed data
    turns = run(db, call, ["haan bolo", "haan le li", "haan le li", "haan le li", "theek", "theek"])
    assert not any("Kitni goliyan" in t.line for t in turns)
    assert turns[-1].ended and call.outcome == "completed"


def test_warmup_includes_check_lines_and_no_stock_question(db, kamla):
    from app.services.warmup import lines_for
    warm = set(lines_for(kamla))
    assert not any("Kitni goliyan" in line for line in warm)
    assert "Metformin, safed gol goli — li ya nahi?" in warm



def test_warmup_covers_the_goodbye_line(db, kamla):
    """The goodbye is fixed text: it must be pre-recorded, or the last turn waits ~2 s on TTS."""
    from app.services.warmup import lines_for
    call = new_call(db, kamla, slot="evening")
    turns = run(db, call, ["haan bolo", "haan le li"])
    assert turns[-1].ended and turns[-1].line in set(lines_for(kamla))


# --- refill alert comes from the tracked pill count; the patient is never asked ----------------------
MORNING_ALL_TAKEN = ["haan bolo", "haan le li", "haan le li", "haan le li", "theek", "theek"]


def refill_alerts(db, p):
    return db.query(Alert).filter_by(patient_id=p.id, type="low_stock", acknowledged_at=None).all()


def clear_alerts(db):
    db.query(Alert).delete()       # the seed data already carries an open Amlodipine refill alert
    db.commit()


def test_low_stock_alerts_family_without_asking(db, kamla):
    clear_alerts(db)
    before = med(db, kamla, "Amlodipine").stock
    turns = run(db, new_call(db, kamla), MORNING_ALL_TAKEN)
    [alert] = refill_alerts(db, kamla)     # only the medicine that is low
    assert alert.priority == "high"
    assert alert.message.startswith(f"Amlodipine: {before - 1} tablets left")
    assert "bata dungi" not in turns[-1].line


def test_open_refill_alert_is_not_repeated(db, kamla):
    clear_alerts(db)
    run(db, new_call(db, kamla), MORNING_ALL_TAKEN)
    run(db, new_call(db, kamla), MORNING_ALL_TAKEN)
    assert len(refill_alerts(db, kamla)) == 1


def test_refill_alert_returns_once_the_old_one_is_acknowledged(db, kamla):
    clear_alerts(db)
    run(db, new_call(db, kamla), MORNING_ALL_TAKEN)
    refill_alerts(db, kamla)[0].acknowledged_at = clock.now()
    db.commit()
    run(db, new_call(db, kamla), MORNING_ALL_TAKEN)
    assert len(refill_alerts(db, kamla)) == 1


def test_ran_out_is_not_alerted_twice(db, kamla):
    clear_alerts(db)
    run(db, new_call(db, kamla), ["haan bolo", "haan le li", "nahi li, khatam ho gayi thi", "haan le li", "theek", "theek"])
    assert refill_alerts(db, kamla) == []
    assert db.query(Alert).filter_by(patient_id=kamla.id, type="ran_out").count() == 1
