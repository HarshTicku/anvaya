"""Venue Wi-Fi down, keys missing or every model failing: a whole call still works on the offline classifier."""
import pytest

from app.engine import nlu
from app.models import Alert, Medicine, Patient
from app.providers import ProviderError, llm
from app.seed import seed
from tests.test_engine import event, new_call, run

pytestmark = pytest.mark.real_nlu   # use the real nlu.classify path, not the test stand-in


@pytest.fixture
def kamla(db):
    seed(db)
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


@pytest.fixture(params=["no_providers", "all_fail"])
def no_llm(request, monkeypatch):
    if request.param == "no_providers":
        monkeypatch.setattr(llm, "usable", lambda: [])
    else:
        def boom(*a, **k):
            raise ProviderError("network down")
        monkeypatch.setattr(llm, "usable", lambda: ["openai", "gemini"])
        monkeypatch.setattr(llm, "module", lambda n: type("M", (), {"generate_json": staticmethod(boom)}))
    monkeypatch.setattr(nlu.settings, "openai_escalation_model", "")


def test_whole_hindi_call_without_any_llm(db, kamla, no_llm):
    call = new_call(db, kamla)
    turns = run(db, call, ["haan bolo", "haan le li", "nahi li", "chakkar aata hai isse", "do din se",
                           "haan le li", "theek", "theek", "chaar", "haan"])
    assert turns[-1].ended and call.outcome == "completed"
    m = lambda b: db.query(Medicine).filter_by(patient_id=kamla.id, brand=b).one()
    assert event(db, m("Metformin")).status == "taken"
    am = event(db, m("Amlodipine"))
    assert am.status == "missed" and am.reason == "side_effect"
    assert event(db, m("Thyroxine")).status == "taken"


def test_red_flag_without_any_llm(db, kamla, no_llm):
    call = new_call(db, kamla)
    turns = run(db, call, ["haan bolo", "seene mein dard ho raha hai"])
    assert turns[-1].ended and "108" in turns[-1].line
    assert db.query(Alert).filter_by(call_id=call.id, priority="red").count() == 1
