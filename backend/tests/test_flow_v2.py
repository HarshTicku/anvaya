"""Shorter, more human call: no end-of-call read-back, pills always described, side remarks noted + acknowledged."""
import pytest

from app import clock
from app.engine import nlu
from app.engine.call_engine import CallEngine
from app.models import Alert, Call, DoseEvent, Medicine, Patient, Symptom
from app.schemas import NLUResult
from app.seed import seed
from tests.conftest import evenings_only


@pytest.fixture
def kamla(db):
    seed(db)
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


def start(db, p, slot="evening"):
    if slot == "evening":
        evenings_only(db, p)
    c = Call(patient_id=p.id, direction="outbound", slot=slot, status="ringing", attempt=1, state={}, transcript=[])
    db.add(c); db.commit()
    e = CallEngine(db, c)
    return c, e, e.start()


def test_call_ends_after_last_question_without_read_back(db, kamla):
    c, e, _ = start(db, kamla)
    for a in ["haan bolo", "haan le li", "theek"]:
        t = e.handle(a)
    t = e.handle("theek")
    assert t.ended and c.outcome == "completed"
    assert "Maine likha" not in t.line and "sahi hai" not in t.line.lower()
    assert t.line.startswith("Bahut achha ji")


def test_unclear_dose_reask_still_describes_the_pill(db, kamla):
    c, e, _ = start(db, kamla)
    e.handle("haan bolo")
    t = e.handle("hmm")
    assert "safed gol goli" in t.line and "Metformin" in t.line


def test_correction_readback_describes_the_pill(db, kamla):
    c, e, _ = start(db, kamla, slot="morning")
    e.handle("haan bolo"); e.handle("haan le li")
    t = e.handle("nahi nahi, metformin nahi li")
    assert "Metformin, safed gol goli" in t.line


def test_every_medicine_line_has_its_look():
    from app.engine.templates import LINES
    for lang, table in LINES.items():
        for key, (text, en) in table.items():
            if "{brand}" in text:
                assert "{look}" in text, f"{lang}.{key} names a medicine without describing it: {text}"


def test_side_remark_is_noted_acknowledged_and_call_moves_on(db, kamla, monkeypatch):
    c, e, _ = start(db, kamla)
    e.handle("haan bolo")
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(
        intent="taken", status="taken", medicine_id=ctx.current_medicine_id, confidence=0.9,
        symptoms=["knee_pain"], extra="Knee pain since yesterday.", translation_en="Yes, took it; my knee hurts since yesterday.",
        ack="Achha, ghutne mein dard hai, samajh sakti hoon.", ack_en="I see, your knee hurts."))
    t = e.handle("haan le li, par kal se ghutne mein dard hai")
    assert t.line.startswith("Achha, ghutne mein dard hai") and "neend" in t.line       # ack, then next question
    m = db.query(Medicine).filter_by(patient_id=kamla.id, brand="Metformin").one()
    assert db.query(DoseEvent).filter_by(medicine_id=m.id, date=clock.now().date(), slot="evening").one().status == "taken"
    s = db.query(Symptom).filter_by(call_id=c.id, kind="concern").one()
    assert s.name == "knee_pain" and s.quote_en == "Knee pain since yesterday."
    assert db.query(Alert).filter_by(call_id=c.id, type="concern").count() == 1


def test_unrelated_chit_chat_is_ignored_and_question_asked_again(db, kamla, monkeypatch):
    """'My grandson is visiting next week' is not health: nothing saved, no family alert, no ack — just re-ask."""
    c, e, _ = start(db, kamla)
    e.handle("haan bolo")
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(intent="off_topic", confidence=0.9))
    t = e.handle("agle hafte mera pota aa raha hai")
    assert t.line == "Metformin, safed gol goli — li ya nahi?"
    assert db.query(Symptom).filter_by(call_id=c.id).count() == 0
    assert db.query(Alert).filter_by(call_id=c.id).count() == 0


def test_side_remark_without_llm_still_noted_with_fixed_line(db, kamla):
    c, e, _ = start(db, kamla)
    e.handle("haan bolo")
    t = e.handle("haan le li par ghutne mein dard hai")   # keywords: taken + knee pain
    assert "bete ko bata dungi" in t.line and "neend" in t.line
    assert db.query(Symptom).filter_by(call_id=c.id, kind="concern").count() == 1


def test_reason_given_with_the_miss_is_not_asked_again(db, kamla):
    c, e, _ = start(db, kamla, slot="morning")
    e.handle("haan bolo"); e.handle("haan le li")
    t = e.handle("nahi li, khatam ho gayi thi")
    assert "Kyun reh gayi" not in t.line and "Thyroxine" in t.line
    assert db.query(Alert).filter_by(call_id=c.id, type="ran_out").count() == 1


def test_family_is_mentioned_once_per_turn(db, kamla, monkeypatch):
    c, e, _ = start(db, kamla)
    e.handle("haan bolo")
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(intent="off_topic", confidence=0.9, extra="something"))
    e.handle("kuch aur baat")
    t = e.handle("kuch aur baat phir se")
    assert t.line.count("bata dungi") <= 1


def test_ran_out_medicine_is_recorded_as_no_stock(db, kamla):
    c, e, _ = start(db, kamla, slot="morning")
    lines = [e.handle(a).line for a in ["haan bolo", "haan le li", "nahi li, khatam ho gayi thi", "haan le li", "theek", "theek"]]
    assert not any("Kitni goliyan" in l for l in lines)
    assert db.query(Medicine).filter_by(patient_id=kamla.id, brand="Amlodipine").one().stock == 0


def test_detailed_bad_sleep_answer_is_not_asked_again(db, kamla, monkeypatch):
    c, e, _ = start(db, kamla)
    e.handle("haan bolo"); e.handle("haan le li")
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(
        intent="wellbeing", wellbeing_ok=False, confidence=0.9, symptoms=["poor_sleep"]))
    t = e.handle("Raat ko neend aaj bekaar aayi. Sirf chaar ghante ki neend.")
    assert "Kya hua" not in t.line and "bhookh" in t.line.lower()


def test_vague_bad_sleep_answer_gets_one_follow_up(db, kamla):
    c, e, _ = start(db, kamla)
    e.handle("haan bolo"); e.handle("haan le li")
    t = e.handle("neend nahi aayi")
    assert "Kya hua" in t.line


@pytest.mark.parametrize("answer,expect_in", [
    ("neend nahi aayi raat bhar, bahut pareshaan rahi", "neend"),
])
def test_fallback_acknowledgement_is_specific_not_generic(db, kamla, monkeypatch, answer, expect_in):
    c, e, _ = start(db, kamla)
    e.handle("haan bolo"); e.handle("haan le li")
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(
        intent="wellbeing", wellbeing_ok=False, confidence=0.9, symptoms=["poor_sleep"], ack=None))
    t = e.handle(answer)
    assert t.line.lower().startswith("achha, neend") and "Ji, samajh gayi" not in t.line


def test_forgot_reason_gets_a_specific_acknowledgement(db, kamla):
    c, e, _ = start(db, kamla, slot="morning")
    e.handle("haan bolo"); e.handle("haan le li"); e.handle("nahi li")
    t = e.handle("bhool gayi")
    assert "bhool" in t.line.lower() and "Thyroxine" in t.line


def test_live_understanding_does_not_ask_for_translations():
    from app.engine import nlu as n
    from app.schemas import NLUContext
    p = n._prompt("bhool gayi", NLUContext(language="hi", expect="reason"))
    assert "translation_en" not in p and "ack_en" not in p
    assert "translation_en" not in str(n.LIVE_SCHEMA_FIELDS)



def test_inbound_call_about_something_unrelated_is_redirected_not_recorded(db, kamla, monkeypatch):
    c = Call(patient_id=kamla.id, direction="inbound", slot=None, status="ringing", attempt=1, state={}, transcript=[])
    db.add(c); db.commit()
    e = CallEngine(db, c); e.start()
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(intent="off_topic", confidence=0.9))
    t = e.handle("mera TV kharab ho gaya hai")
    assert "sehat" in t.line and not t.ended
    assert db.query(Alert).filter_by(call_id=c.id).count() == 0


def test_prompt_limits_extra_to_health():
    from app.schemas import NLUContext
    p = nlu._prompt("haan le li, pota aa raha hai", NLUContext(language="hi", expect="dose"))
    assert "health" in p.split("- extra:")[1].split("\n")[0].lower()


def test_extra_marked_not_health_is_ignored(db, kamla, monkeypatch):
    """nano filled `extra` for grandson/rain news 7/10 times; only a health topic (or a symptom) is noted."""
    c, e, _ = start(db, kamla)
    e.handle("haan bolo")
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(
        intent="taken", status="taken", medicine_id=ctx.current_medicine_id, confidence=0.9,
        extra="grandson will come next week", extra_topic="not_health", ack="Achha, pota aa raha hai."))
    t = e.handle("haan le li, aur pota bhi aa raha hai")
    assert t.line.startswith("Raat ko neend") and db.query(Alert).filter_by(call_id=c.id).count() == 0


def test_extra_with_a_health_topic_is_noted(db, kamla, monkeypatch):
    c, e, _ = start(db, kamla)
    e.handle("haan bolo")
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(
        intent="taken", status="taken", medicine_id=ctx.current_medicine_id, confidence=0.9,
        extra="feels low since husband passed", extra_topic="mood"))
    e.handle("haan le li, par mann udaas rehta hai")
    assert db.query(Alert).filter_by(call_id=c.id, type="concern").count() == 1


def test_unrelated_answer_to_appetite_question_is_asked_again(db, kamla, monkeypatch):
    c, e, _ = start(db, kamla)
    for a in ["haan bolo", "haan le li", "theek"]:
        e.handle(a)
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(intent="off_topic", confidence=0.9))
    t = e.handle("vo sab chhodo, mujhse shaadi karoge?")
    assert not t.ended and "bhookh" in t.line.lower()


def test_vague_other_reason_from_llm_still_asks_why(db, kamla, monkeypatch):
    c, e, _ = start(db, kamla, slot="morning")
    e.handle("haan bolo"); e.handle("haan le li")
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(
        intent="not_taken", status="missed", reason="other", medicine_id=ctx.current_medicine_id, confidence=0.9))
    assert "Kyun reh gayi" in e.handle("nahi li").line
