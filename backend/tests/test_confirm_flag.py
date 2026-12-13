"""An emergency is confirmed once before the call ends, so one misheard or unexpected phrase can't end it.
Anything but a clear "no" counts as yes, and a call that drops before the answer still alerts the family."""
import pytest

from app import clock
from app.engine.call_engine import CallEngine
from app.models import Alert, Call, Patient, Symptom
from app.seed import seed


@pytest.fixture
def kamla(db):
    seed(db)
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


@pytest.fixture
def asked(db, kamla):
    """A call where Anvaya has just asked to confirm chest pain."""
    c = Call(patient_id=kamla.id, direction="outbound", slot="morning", status="ringing", attempt=1, state={}, transcript=[])
    db.add(c); db.commit()
    e = CallEngine(db, c)
    e.start()
    e.handle("haan bolo")
    t = e.handle("seene mein dard hai")
    return c, e, t


def red(db, call):
    return db.query(Alert).filter_by(call_id=call.id, priority="red").all()


def test_an_emergency_is_asked_about_before_the_call_ends(db, asked):
    c, _, t = asked
    assert not t.ended and t.step == "confirm_flag"
    assert t.line == "Seene mein dard — kya abhi aisa ho raha hai? Haan ya na."
    assert c.status == "in_progress" and red(db, c) == []
    [note] = db.query(Alert).filter_by(call_id=c.id).all()     # the family can already see it
    assert note.priority == "normal" and "chest pain" in note.message


@pytest.mark.parametrize("answer", ["haan", "seene mein dard hai", "pata nahi kya hua", "kya?", "seene mein dard nahi ruk raha"])
def test_anything_but_a_clear_no_ends_the_call_as_an_emergency(db, asked, answer):
    c, e, _ = asked
    t = e.handle(answer)
    assert t.ended and "108" in t.line and c.outcome == "red_flag"
    [a] = red(db, c)
    assert "chest pain" in a.message


@pytest.mark.parametrize("event", ["silence", "noisy"])
def test_no_answer_is_treated_as_yes(db, asked, event):
    c, e, _ = asked
    assert e.handle(None, event=event).ended and len(red(db, c)) == 1


@pytest.mark.parametrize("answer", ["nahi", "seene mein dard nahi hai"])
def test_a_clear_no_carries_on_with_the_check_in(db, asked, answer):
    c, e, _ = asked
    t = e.handle(answer)
    assert not t.ended and t.step == "dose" and "le li?" in t.line
    assert red(db, c) == [] and c.status == "in_progress"
    assert "said no" in db.query(Alert).filter_by(call_id=c.id).one().message


def test_mentioning_it_again_after_saying_no_ends_the_call(db, asked):
    c, e, _ = asked
    e.handle("nahi")
    assert e.handle("seene mein dard ho raha hai").ended and len(red(db, c)) == 1


def test_dropping_before_the_answer_still_alerts_the_family(client, db, asked):
    c, _, _ = asked
    client.post(f"/calls/{c.id}/end")
    db.expire_all()
    [a] = red(db, c)
    assert "chest pain" in a.message and "before confirming" in a.message
    assert db.query(Symptom).filter_by(call_id=c.id, name="chest_pain").count() == 1


def test_the_confirmation_line_exists_in_every_language():
    from app.engine import templates as T
    for lang in ("hi", "ta", "mr", "en"):
        text, _ = T.line(lang, "confirm_flag", symptom_word=T.SYMPTOM_WORD[lang]["chest_pain"])
        assert T.SYMPTOM_WORD[lang]["chest_pain"].lower() in text.lower()
