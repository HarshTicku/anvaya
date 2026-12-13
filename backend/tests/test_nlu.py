"""Answers are understood only by the LLM chain: next model if one is unsure or fails; red flags always added."""
import pytest

from app.engine import nlu
from app.providers import ProviderError, gemini, llm, openai_api
from app.schemas import MedInfo, NLUContext

pytestmark = pytest.mark.real_nlu

MEDS = [MedInfo(id=1, brand="Metformin", generic="metformin", purpose="sugar", look="safed gol goli")]
CTX = NLUContext(language="hi", expect="dose", medicines=MEDS, current_medicine_id=1, question="Metformin le li?")


@pytest.fixture
def models(monkeypatch):
    """Two fake models: set .openai / .gemini to a dict result or an Exception."""
    class M:
        openai = gemini_ = None
        calls = []
    m = M()
    monkeypatch.setattr(llm, "usable", lambda: ["openai", "gemini"])
    def make(name):
        def gen(prompt, schema, **k):
            m.calls.append(name)
            v = getattr(m, "openai" if name == "openai" else "gemini_")
            if isinstance(v, Exception):
                raise v
            return v
        return type("Mod", (), {"generate_json": staticmethod(gen)})
    monkeypatch.setattr(llm, "module", make)
    return m


def test_first_model_understands_second_not_asked(models):
    models.openai = {"intent": "taken", "status": "taken", "medicine_id": 1, "confidence": 0.95}
    r = nlu.classify("haan subah wali le li thi", CTX)
    # the stronger OpenAI model may already be running alongside nano; the next provider is never asked
    assert r.status == "taken" and "gemini" not in models.calls


def test_unsure_model_escalates_to_next(models):
    models.openai = {"intent": "unclear", "confidence": 0.3}
    models.gemini_ = {"intent": "taken", "status": "taken", "medicine_id": 1, "confidence": 0.9}
    r = nlu.classify("hmm haan wo le li thi shayad", CTX)
    assert r.status == "taken" and models.calls == ["openai", "openai", "gemini"]   # nano, mini, then Gemini


def test_failing_model_escalates_then_unclear_if_nobody_understands(models):
    models.openai = ProviderError("down")
    models.gemini_ = {"intent": "unclear", "confidence": 0.2}
    r = nlu.classify("...", CTX)
    assert r.intent == "unclear" and models.calls == ["openai", "openai", "gemini"]


def test_no_models_at_all_uses_the_offline_classifier(monkeypatch):
    """No key / no internet: the call must not stall. The brief's rule: on LLM failure, fall back to a fixed script."""
    monkeypatch.setattr(llm, "usable", lambda: [])
    r = nlu.classify("haan subah wali le li thi", CTX)
    assert r.intent == "taken" and r.status == "taken" and r.source == "offline"


def test_every_model_failing_uses_the_offline_classifier(models):
    models.openai = ProviderError("down")
    models.gemini_ = ProviderError("overloaded")
    r = nlu.classify("nahi li, chakkar aata hai", CTX)
    assert r.status == "missed" and r.reason == "side_effect" and r.source == "offline"
    assert models.calls == ["openai", "openai", "gemini"]


def test_a_model_saying_unclear_is_not_overridden_by_keywords(models):
    """Only a failure falls back. A model that answered 'unclear' stands: never guess."""
    models.openai = {"intent": "unclear", "confidence": 0.2}
    models.gemini_ = {"intent": "unclear", "confidence": 0.2}
    r = nlu.classify("haan le li", CTX)
    assert r.intent == "unclear" and r.source is None


def test_offline_still_unclear_when_keywords_cannot_tell(monkeypatch):
    monkeypatch.setattr(llm, "usable", lambda: [])
    assert nlu.classify("woh to pata nahi kya hua", CTX).intent == "unclear"


def test_empty_text_is_unclear_without_calling_anything(monkeypatch):
    monkeypatch.setattr(llm, "usable", lambda: [])
    assert nlu.classify("", CTX).intent == "unclear"


def test_unknown_medicine_id_dropped(models):
    models.openai = {"intent": "taken", "status": "taken", "medicine_id": 999, "confidence": 0.9}
    assert nlu.classify("haan subah wali le li thi", CTX).medicine_id is None


def test_red_flags_always_added_even_if_model_misses_them(models):
    models.openai = {"intent": "concern", "symptoms": [], "confidence": 0.9}
    assert "breathlessness" in nlu.classify("saans phool rahi hai", CTX).symptoms


def test_prompt_asks_for_side_remarks_on_every_step():
    p = nlu._prompt("haan le li, ghutne mein dard hai", CTX)
    assert "extra:" in p and "ack:" not in p


def test_llm_red_flags_without_evidence_are_dropped(models):
    """gpt-5.4-nano listed ALL red flags for a plain 'Haan le li' 3 of 4 times -> call ended with an emergency."""
    models.openai = {"intent": "taken", "status": "taken", "medicine_id": 1, "confidence": 0.9,
                     "symptoms": ["chest_pain", "breathlessness", "fainting", "confusion", "blood_in_cough"]}
    assert nlu.classify("Haan le li", CTX).symptoms == []


def test_llm_red_flag_kept_when_its_quote_is_really_in_the_sentence(models):
    models.openai = {"intent": "concern", "confidence": 0.9, "symptoms": ["breathlessness"],
                     "evidence": "saans lena mushkil"}
    assert "breathlessness" in nlu.classify("aaj saans lena mushkil ho raha hai", CTX).symptoms


def test_llm_red_flag_with_made_up_quote_is_dropped(models):
    models.openai = {"intent": "not_taken", "status": "missed", "confidence": 0.9, "symptoms": ["chest_pain"],
                     "evidence": "seene mein dard"}
    assert nlu.classify("Nahi li, khatam ho gayi thi", CTX).symptoms == []


def test_ordinary_symptoms_from_llm_are_kept(models):
    models.openai = {"intent": "taken", "status": "taken", "confidence": 0.9, "symptoms": ["knee_pain"]}
    assert nlu.classify("haan le li, ghutne mein dard hai", CTX).symptoms == ["knee_pain"]


def test_prompt_never_says_always_include_symptoms():
    p = nlu._prompt("haan le li", CTX)
    assert "Always include" not in p and "NEVER" in p and "evidence" in p


def test_unsure_nano_escalates_to_stronger_openai_model_before_gemini(monkeypatch):
    from app.config import settings
    seen = []
    monkeypatch.setattr(llm, "usable", lambda: ["openai", "gemini"])
    def oa(prompt, schema, model=None, **k):
        seen.append(model or settings.openai_model)
        return {"intent": "unclear", "confidence": 0.3} if (model or settings.openai_model) == settings.openai_model \
            else {"intent": "taken", "status": "taken", "medicine_id": 1, "confidence": 0.9}
    def gm(*a, **k):
        seen.append("gemini"); return {"intent": "unclear", "confidence": 0.2}
    monkeypatch.setattr(llm, "module", lambda n: type("M", (), {"generate_json": staticmethod(oa if n == "openai" else gm)}))
    r = nlu.classify("woh wali le li thi shayad", CTX)
    # both OpenAI models are asked at once; Gemini is never needed
    assert r.status == "taken" and sorted(seen) == sorted([settings.openai_model, settings.openai_escalation_model])


def test_escalation_model_runs_alongside_nano_so_an_unsure_turn_costs_one_round_trip(monkeypatch):
    import time as _t
    from app.config import settings
    monkeypatch.setattr(llm, "usable", lambda: ["openai"])
    def oa(prompt, schema, model=None, **k):
        _t.sleep(0.3)
        return {"intent": "unclear", "confidence": 0.3} if model is None \
            else {"intent": "taken", "status": "taken", "medicine_id": 1, "confidence": 0.9}
    monkeypatch.setattr(llm, "module", lambda n: type("M", (), {"generate_json": staticmethod(oa)}))
    t0 = _t.monotonic()
    r = nlu.classify("woh wali le li thi shayad", CTX)
    assert r.status == "taken" and _t.monotonic() - t0 < 0.5  # ~0.3 s, not 0.6 s


def test_confident_nano_does_not_wait_for_the_slower_model(monkeypatch):
    import time as _t
    monkeypatch.setattr(llm, "usable", lambda: ["openai"])
    def oa(prompt, schema, model=None, **k):
        if model:
            _t.sleep(1.0)
        return {"intent": "taken", "status": "taken", "medicine_id": 1, "confidence": 0.9}
    monkeypatch.setattr(llm, "module", lambda n: type("M", (), {"generate_json": staticmethod(oa)}))
    t0 = _t.monotonic()
    assert nlu.classify("haan le li", CTX).status == "taken"
    assert _t.monotonic() - t0 < 0.5


def test_a_fast_confident_stronger_model_does_not_wait_for_slow_nano(monkeypatch):
    import time as _t
    monkeypatch.setattr(llm, "usable", lambda: ["openai"])
    def oa(prompt, schema, model=None, **k):
        if model is None:
            _t.sleep(1.0)  # nano slow
        return {"intent": "taken", "status": "taken", "medicine_id": 1, "confidence": 0.9}
    monkeypatch.setattr(llm, "module", lambda n: type("M", (), {"generate_json": staticmethod(oa)}))
    t0 = _t.monotonic()
    assert nlu.classify("haan le li", CTX).status == "taken"
    assert _t.monotonic() - t0 < 0.5
