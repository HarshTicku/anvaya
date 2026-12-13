"""Getting the real reason for a missed dose, plus the shorter call: what Anvaya says for each kind of answer.
The AI's reading of each answer is given explicitly, so these test the call flow, not the AI."""
import pytest

from app.config import settings
from app.engine import nlu
from app.engine.call_engine import CallEngine
from app.models import Alert, Call, DoseEvent, Medicine, Patient
from app.schemas import NLUResult
from app.seed import seed


def says(intent, confidence=0.9, **kw):
    return NLUResult(intent=intent, confidence=confidence, **kw)


YES = says("yes")
TOOK = says("taken", status="taken")
MISSED = says("not_taken", status="missed")
FINE = says("wellbeing", wellbeing_ok=True)
VAGUE = says("reason", reason="vague")
UNRELATED = says("off_topic")
FORGOT = says("reason", reason="forgot")


@pytest.fixture
def kamla(db):
    seed(db)
    db.query(Alert).delete()
    db.commit()
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


@pytest.fixture
def talk(db, kamla, monkeypatch):
    """talk(reading, ...) -> Anvaya's next line. One call, morning by default."""
    class Talk:
        def __init__(self):
            self.open("morning")

        def open(self, slot):
            self.call = Call(patient_id=kamla.id, direction="outbound", slot=slot, status="ringing", attempt=1,
                             state={}, transcript=[])
            db.add(self.call)
            db.commit()
            self.engine = CallEngine(db, self.call)
            self.first = self.engine.start()

        def __call__(self, reading, text="kuch"):
            monkeypatch.setattr(nlu, "classify", lambda t, ctx: reading.model_copy())
            self.turn = self.engine.handle(text)
            return self.turn.line
    return Talk()


def reason_of(db, brand):
    m = db.query(Medicine).filter_by(brand=brand).first()
    ev = db.query(DoseEvent).filter_by(medicine_id=m.id, slot="morning").order_by(DoseEvent.id.desc()).first()
    return ev.reason, ev.note


def alerts(db, type_):
    return db.query(Alert).filter_by(type=type_).all()


def miss_first(talk):
    talk(YES)
    return talk(MISSED)          # -> "Kyun reh gayi?"


def test_vague_answer_gets_one_follow_up_with_choices(db, talk):
    assert "Kyun reh gayi" in miss_first(talk)
    assert talk(VAGUE, "bas aise hi") == "Yaad nahi raha, ya lene se koi takleef hui?"
    talk(FORGOT, "yaad nahi raha")
    assert reason_of(db, "Metformin")[0] == "forgot"


def test_unrelated_answer_is_steered_back_to_the_medicine(db, talk):
    miss_first(talk)
    assert talk(UNRELATED, "aaj mausam accha hai") == "Ji. Aur Metformin, safed gol goli, kyun reh gayi?"


def test_still_unclear_saves_their_words_and_tells_family_once(db, talk):
    miss_first(talk)
    talk(VAGUE, "bas aise hi")
    line = talk(VAGUE, "pata nahi")
    assert "woh dekh lenge" in line and "le li?" in line          # moves on to the next medicine
    reason, note = reason_of(db, "Metformin")
    assert reason == "not_given" and "bas aise hi" in note and "pata nahi" in note
    [a] = alerts(db, "missed_reason")
    assert a.priority == "normal" and "Metformin" in a.message


@pytest.mark.parametrize("reading", [says("unclear", 0.2), says("dont_know"), says("no"),
                                     says("reason", 0.3, reason="forgot")])
def test_any_answer_without_a_cause_gets_the_follow_up(talk, reading):
    miss_first(talk)
    assert talk(reading).startswith("Yaad nahi raha")


def test_refusal_is_not_argued_with_and_alerts_family(db, talk):
    miss_first(talk)
    line = talk(says("reason", reason="refused"), "mujhe nahi leni")
    assert line.startswith("Theek hai ji. Main aapke bete ko bata dungi.")
    assert reason_of(db, "Metformin")[0] == "refused"
    [a] = alerts(db, "missed_reason")
    assert a.priority == "high"


def test_health_remark_instead_of_a_reason_is_noted_then_asked_again(db, talk):
    miss_first(talk)
    line = talk(says("off_topic", extra="knee pain", extra_topic="pain"), "ghutne mein dard hai")
    assert line.endswith("Ji. Aur Metformin, safed gol goli, kyun reh gayi?")
    assert len(alerts(db, "concern")) == 1


def test_vague_reason_given_with_the_dose_answer_is_still_asked(talk):
    talk(YES)
    assert "Kyun reh gayi" in talk(says("not_taken", status="missed", reason="vague"))


def test_second_missed_medicine_asks_if_it_is_the_same_reason(db, talk):
    miss_first(talk)
    talk(FORGOT)
    assert talk(MISSED) == "Amlodipine, chhoti peeli goli, bhi isi wajah se reh gayi?"
    talk(YES, "haan")
    assert reason_of(db, "Amlodipine")[0] == "forgot"


def test_same_side_effect_is_not_asked_since_when_again(db, talk):
    miss_first(talk)
    talk(says("reason", reason="side_effect", symptoms=["dizziness"]))
    talk(says("reason", extra="2 days"))                  # since when
    talk(MISSED)
    line = talk(YES, "haan")
    assert "kab se" not in line and "le li?" in line
    assert reason_of(db, "Amlodipine")[0] == "side_effect"
    assert len(alerts(db, "side_effect")) == 2


@pytest.mark.parametrize("reading", [says("no"), says("unclear", 0.2), UNRELATED])
def test_not_the_same_reason_asks_why_with_its_own_follow_up(talk, reading):
    miss_first(talk)
    talk(FORGOT)
    talk(MISSED)
    assert "Kyun reh gayi" in talk(reading)
    assert talk(VAGUE).startswith("Yaad nahi raha")


def test_a_different_reason_is_used_directly(db, talk):
    miss_first(talk)
    talk(FORGOT)
    talk(MISSED)
    talk(says("reason", reason="ran_out"), "nahi, khatam ho gayi")
    assert reason_of(db, "Amlodipine")[0] == "ran_out"


def test_no_shortcut_after_a_reason_that_was_never_given(talk):
    miss_first(talk)
    talk(VAGUE)
    talk(VAGUE)
    assert "Kyun reh gayi" in talk(MISSED)


def test_greeting_is_short(talk):
    assert talk.first.line.endswith("Abhi baat karein?")


def test_evening_call_skips_sleep_and_appetite(talk):
    talk.open("evening")
    talk(YES)
    talk(TOOK)
    assert talk.turn.ended and "neend" not in talk.turn.line


def test_patient_without_morning_medicine_is_asked_in_the_evening(db, kamla, talk):
    for m in kamla.medicines:
        m.times = ["evening"]
    db.commit()
    talk.open("evening")
    talk(YES)
    for _ in kamla.medicines:
        line = talk(TOOK)
    assert "neend" in line


def test_each_question_sends_its_pause(talk):
    assert talk.first.pause_ms == 1000                      # greeting
    talk(YES)
    assert talk.turn.pause_ms == 1000                       # le li?
    talk(MISSED)
    assert talk.turn.pause_ms == 2200                       # why
    talk(FORGOT)
    talk(TOOK)
    talk(TOOK)
    assert "neend" in talk.turn.line and talk.turn.pause_ms == 1500


def test_yes_with_no_new_cause_counts_as_the_same_reason(db, talk):
    miss_first(talk)
    talk(FORGOT)
    talk(MISSED)
    talk(says("yes", reason="other"), "haan wahi baat hai")
    assert reason_of(db, "Amlodipine")[0] == "forgot"


def test_demo_switch_asks_sleep_and_appetite_on_the_evening_call(talk, monkeypatch):
    monkeypatch.setattr(settings, "wellbeing_every_call", True)
    talk.open("evening")
    talk(YES)
    assert "neend" in talk(TOOK)


def test_goodbye_does_not_say_very_good_after_a_problem(talk):
    miss_first(talk)
    talk(FORGOT, "bhool gayi")
    for _ in range(8):
        line = talk(YES)
        if talk.turn.ended:
            break
    assert talk.turn.ended and "Bahut achha" not in line and "phir baat karenge" in line


def test_goodbye_still_says_very_good_when_all_is_well(talk):
    for _ in range(8):
        line = talk(YES)
        if talk.turn.ended:
            break
    assert talk.turn.ended and "Bahut achha ji." in line
