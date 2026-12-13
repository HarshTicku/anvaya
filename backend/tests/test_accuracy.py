"""Accuracy fixes found by the eval (backend/eval/run_nlu.py), kept as regression tests.
The red-flag check here runs on EVERY answer, LLM or not, so these matter even when an LLM is up."""
import pytest

from app.engine import keywords as kw
from app.engine import nlu
from app.engine.offline_nlu import classify_keywords
from app.schemas import MedInfo, NLUContext

MEDS = [
    MedInfo(id=1, brand="Metformin", generic="metformin", purpose="sugar", look="safed gol goli",
            aliases=["metphormin", "sugar wali", "sugar ki goli", "glycomet"]),
    MedInfo(id=2, brand="Amlodipine", generic="amlodipine", purpose="BP", look="chhoti peeli goli",
            aliases=["bp wali", "amlo", "bp ki goli"]),
]


def ctx(expect, lang="hi", cur=1):
    return NLUContext(language=lang, expect=expect, medicines=MEDS, current_medicine_id=cur)


# --------------------------------------------------------------------------- red flags: recall
@pytest.mark.parametrize("text,flag", [
    ("saans phoolti hai", "breathlessness"),            # stem: phool -> phoolti
    ("chhatit dukhtay", "chest_pain"),                  # Marathi stem
    ("dham lagtay", "breathlessness"),
    ("I can't breathe properly", "breathlessness"),     # apostrophe used to break the match
    ("le li, par seene mein thoda dard hai", "chest_pain"),  # a word in between
    ("chhati bhaari lag rahi hai", "chest_pain"),       # body word + symptom word
    ("my chest feels tight and heavy", "chest_pain"),
    ("blood when I cough", "blood_in_cough"),
    ("thook mein khoon aa raha hai", "blood_in_cough"),
    ("I blacked out this morning", "fainting"),
    ("aankhon ke aage andhera aa gaya", "fainting"),
    ("நெஞ்சுல ஒரே வலி", "chest_pain"),
    ("dimag kaam nahi kar raha", "confusion"),
    ("seene mein dard nahi ruk raha", "chest_pain"),    # "won't stop" is NOT a negation
    ("saans nahi aa rahi theek se", "breathlessness"),  # here "nahi" IS the symptom
])
def test_red_flag_is_caught(text, flag):
    assert flag in kw.detect_red_flags(text)


# --------------------------------------------------------------------------- red flags: no false alarm
@pytest.mark.parametrize("text", [
    "seene mein dard nahi hai, bas thakaan",
    "no chest pain, just tired",
    "நெஞ்சு வலி இல்லை",
    "saans lene mein dikkat nahi hai",
    "no breathing problems, just a cold",
    "aapki baat samajh nahi aa rahi, phir se boliye",   # can't hear Anvaya, not confused
    "pain in my knee and my chest is fine",
    "breathing is fine",
    "chhati mein jalan hoti hai khana khane ke baad",   # heartburn
    "haan le li",
])
def test_no_false_red_flag(text):
    assert kw.detect_red_flags(text) == []


def test_negated_flag_does_not_end_the_call_even_with_an_llm(monkeypatch):
    """The fixed rule is unioned into every LLM result: a negated symptom must not slip in from it."""
    from app.schemas import NLUResult
    monkeypatch.setattr(nlu, "_understand", lambda text, c: NLUResult(intent="concern", confidence=0.9))
    r = nlu.classify("seene mein dard nahi hai, bas thakaan", ctx("concern"))
    assert not set(r.symptoms) & nlu.EMERGENCY


# --------------------------------------------------------------------------- numbers
@pytest.mark.parametrize("text,lang,n", [
    ("das... nahi nahi baarah", "hi", 12),   # used to add up to 22
    ("twelve, no wait, fourteen", "en", 14),  # used to be 26
    ("ek patta hai, das wala", "hi", 10),     # used to be 11
    ("khatam, ek bhi nahi", "hi", 0),
    ("none left", "en", 0),
    ("khatam hone wali hai, do bachi", "hi", 2),
    ("twenty five", "en", 25),
    ("do sau pachaas", "hi", 250),
    ("ek sau chaalees", "hi", 140),
])
def test_parse_number(text, lang, n):
    assert kw.parse_number(text, lang) == n


def test_dont_know_is_not_a_number():
    assert kw.parse_number("I don't know, I'll have to check", "en") is None
    assert classify_keywords("I don't know, I'll have to check", ctx("number", "en")).intent == "dont_know"


def test_a_reading_takes_the_first_number_after_sugar():
    limits = {"sugar_max": 250, "sugar_min": 70, "bp_sys_max": 160, "bp_sys_min": 90}
    assert kw.reading_out_of_limits("sugar 320 thi aur bp 140", None, limits) == "sugar_high"


# --------------------------------------------------------------------------- offline classifier: doses
@pytest.mark.parametrize("text,status", [
    ("goli khatam ho gayi thi", "missed"),            # "ho" (Marathi yes) used to make this "taken"
    ("nahi li... arre haan li thi, nashte ke saath", "taken"),  # last statement wins
    ("haan... nahi nahi, aaj nahi li", "missed"),
    ("nahi... ho ho ghetli", "taken"),
    ("li hai na, roz leti hoon", "taken"),            # "na" as a question tag is not a "no"
    ("nhi li", "missed"),
    ("I'll take it now", "pending"),
    ("lene wali thi par bhool gayi", "missed"),
    ("sugar wali le li, bp wali nahi", "taken"),      # asked about the sugar tablet
])
def test_dose_status(text, status):
    assert classify_keywords(text, ctx("dose")).status == status


@pytest.mark.parametrize("text", ["le li hogi, bahu deti hai", "shayad li thi", "I think so",
                                  "சாப்பிட்டேன்னு நினைக்கிறேன்"])
def test_a_hedge_is_unclear_not_taken(text):
    r = classify_keywords(text, ctx("dose", "ta" if "ச" in text else "hi"))
    assert r.intent == "unclear" and r.status != "taken"


def test_red_flag_at_the_dose_question_is_a_concern_not_a_dose():
    r = classify_keywords("seene mein dard ho raha hai", ctx("dose"))
    assert r.intent == "concern" and r.status is None and "chest_pain" in r.symptoms


def test_another_medicine_only_is_not_attributed_to_this_one():
    assert classify_keywords("Metformin le li", ctx("dose", cur=2)).status != "taken"


def test_correction_names_the_right_medicine():
    r = classify_keywords("nahi nahi Metformin le li thi, maine galat bola tha", ctx("dose", cur=2))
    assert (r.intent, r.medicine_id, r.status) == ("correction", 1, "taken")


def test_confirm_with_a_new_number_is_the_number():
    r = classify_keywords("nahi, baarah", ctx("confirm"))
    assert (r.intent, r.value) == ("number", 12)


def test_nothing_else_in_tamil_is_no():
    assert classify_keywords("இல்லை, எல்லாம் நல்லா இருக்கு", ctx("concern", "ta")).intent == "no"


# --------------------------------------------------------------------------- the eval itself, as a guard
def test_eval_safety_counts_do_not_regress(monkeypatch):
    """Offline classifier on the tuning set: no false 'taken', no false 'yes', every red flag, no false alarm.
    If a vocabulary change breaks one of these, this fails before the demo does."""
    from app.config import settings
    from eval import run_nlu
    monkeypatch.setattr(settings, "llm_providers", "")
    _, rows = run_nlu.run("", None, False, None, None, "tuning")
    bad = {k: [r["case"]["id"] for r in rows if r[k]] for k in ("false_taken", "false_yes", "missed_flag", "false_flag")}
    assert bad == {"false_taken": [], "false_yes": [], "missed_flag": [], "false_flag": []}
    assert sum(r["correct"] for r in rows) / len(rows) >= 0.9
