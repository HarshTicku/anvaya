"""Anvaya's AI-written acknowledgement: echoes what the patient said, never advises. Unsafe -> fixed template."""
import pytest

from tests.conftest import evenings_only
from app.engine import nlu
from app.engine.ack import safe_ack
from app.engine.call_engine import CallEngine
from app.models import Call, Patient
from app.providers import llm
from app.schemas import MedInfo, NLUContext, NLUResult
from app.seed import seed

MEDS = ["Metformin", "Amlodipine", "Thyroxine"]


@pytest.mark.parametrize("text", [
    "Achha, aaj bhookh kam lagi. Main aapke bete ko bata dungi.",
    "Bure sapne pareshan karte hain, samajh sakti hoon.",
    "Chakkar aana sach mein takleef wali baat hai.",
])
def test_accepts_warm_reflective_hindi(text):
    assert safe_ack(text, "hi", MEDS) == text


@pytest.mark.parametrize("text,why", [
    ("Kya aapne khana khaya?", "asks a question"),
    ("Metformin se chakkar aa sakta hai.", "names a medicine"),
    ("Dawai thodi der baad lijiye.", "medicine + advice"),
    ("Aaram kijiye, sab theek ho jayega.", "advice / promise"),
    ("Doctor se zaroor milna.", "sends to doctor"),
    ("Aapki sugar badh gayi hogi.", "diagnosis"),
    ("Achha, 2 goliyan kam hain.", "number that isn't a duration"),
    ("अच्छा, समझ गई।", "wrong script for hi (Devanagari)"),
    ("Achha " * 20, "too long"),
    ("", "empty"),
])
def test_rejects_unsafe(text, why):
    assert safe_ack(text, "hi", MEDS) is None, why


def test_tamil_must_be_tamil_script():
    assert safe_ack("சரி, தூக்கம் சரியா வரலை, புரியுது.", "ta", MEDS)
    assert safe_ack("Sari, thookam varala.", "ta", MEDS) is None


@pytest.fixture
def kamla(db):
    seed(db)
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


def _at_appetite(db, kamla):
    evenings_only(db, kamla)
    c = Call(patient_id=kamla.id, direction="outbound", slot="evening", status="ringing", attempt=1, state={}, transcript=[])
    db.add(c); db.commit()
    e = CallEngine(db, c); e.start()
    for a in ["haan bolo", "haan le li", "theek"]:
        e.handle(a)
    return e


def test_engine_speaks_safe_ack_then_scripted_question(db, kamla, monkeypatch):
    e = _at_appetite(db, kamla)
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(
        intent="wellbeing", wellbeing_ok=False, confidence=0.9, translation_en="No appetite today.",
        ack="Achha, aaj bhookh kam lagi.", ack_en="I see, less appetite today."))
    t = e.handle("bhookh nahi lagi aaj")
    assert t.line == "Achha, aaj bhookh kam lagi. Kya hua, thoda bataiye?"
    assert "likh liya" not in t.line


def test_engine_falls_back_when_ack_unsafe(db, kamla, monkeypatch):
    e = _at_appetite(db, kamla)
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(
        intent="wellbeing", wellbeing_ok=False, confidence=0.9, ack="Khana kha ke dawai lijiye."))
    t = e.handle("bhookh nahi lagi")
    e2 = e.handle("bahut kam khaya")      # followup: no ack at all -> fixed template
    assert "dawai" not in t.line
    assert e2.line.startswith("Ji, samajh gayi.")






def test_patient_reasons_in_their_own_words_are_fine():
    assert safe_ack("Achha, chakkar aate the isliye chhod diya, samajh sakti hoon.", "hi", MEDS)


@pytest.mark.parametrize("text", ["Achha beta, akela lag raha hai.", "Chhod dijiye, theek hai.", "Isko chhod do."])
def test_rejects_disrespect_and_stop_advice(text):
    assert safe_ack(text, "hi", MEDS) is None


def test_prompt_asks_for_warmth_and_respect():
    p = nlu._prompt("akela lagta hai", NLUContext(language="hi", expect="concern"))
    assert "samajh sakti hoon" in p and "beta" in p


@pytest.mark.parametrize("text", ["Aapki himmat ki baat hai, samajh sakti hoon.", "Main aapki beti ko bata dungi.",
                                  "Achha, kismat ki baat hai."])
def test_innocent_words_are_not_blocked(text):
    assert safe_ack(text, "hi", MEDS) == text


def test_calling_the_elder_beti_is_blocked():
    assert safe_ack("Achha beti, samajh gayi.", "hi", MEDS) is None


def test_durations_the_patient_gave_are_fine_but_doses_are_not():
    assert safe_ack("Achha, aaj aapki neend bekaar rahi, sirf 4 ghante.", "hi", MEDS)
    assert safe_ack("Achha, 2 din se aisa hai.", "hi", MEDS)
    assert safe_ack("Achha, 2 goli bachi hain.", "hi", MEDS) is None
    assert safe_ack("Achha, 500 mg.", "hi", MEDS) is None
