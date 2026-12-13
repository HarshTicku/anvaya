"""Anvaya only gathers: no praise, sympathy or judgement in anything she says, and no AI-written replies."""
import pytest

from app.engine import nlu
from app.engine import templates as T
from app.engine.call_engine import CallEngine
from app.models import Call, Patient
from app.schemas import NLUContext, NLUResult
from app.seed import seed
from tests.conftest import evenings_only

FEEDBACK = ["bahut achha", "achha", "koi baat nahi", "samajh", "theek hai", "harkat nahi", "samajla",
            "பரவாயில்லை", "புரியுது", "புரிஞ்சுது", "that's okay", "that's alright", "i see", "got it", "thank you for",
            "please take"]


@pytest.mark.parametrize("lang", list(T.LINES))
def test_no_line_praises_sympathises_or_judges(lang):
    spoken = {k: v[0].lower() for k, v in T.LINES[lang].items()}
    assert {k: v for k, v in spoken.items() if any(w in v for w in FEEDBACK)} == {}


def test_the_model_is_not_asked_to_write_replies():
    for expect in ("wellbeing", "reason", "concern", "dose"):
        p = nlu._prompt("akela lagta hai", NLUContext(language="hi", expect=expect))
        assert "ack" not in p.split('Patient said')[0].lower().replace("back", "")


@pytest.fixture
def kamla(db):
    seed(db)
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


def test_a_complaint_gets_only_the_next_question(db, kamla, monkeypatch):
    evenings_only(db, kamla)
    c = Call(patient_id=kamla.id, direction="outbound", slot="evening", status="ringing", attempt=1, state={}, transcript=[])
    db.add(c); db.commit()
    e = CallEngine(db, c); e.start()
    for a in ["haan bolo", "haan le li", "theek"]:
        e.handle(a)
    monkeypatch.setattr(nlu, "classify", lambda text, ctx: NLUResult(intent="wellbeing", wellbeing_ok=False, confidence=0.9))
    assert e.handle("bhookh nahi lagi").line == "Kya hua, thoda bataiye?"
