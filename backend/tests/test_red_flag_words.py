"""The fixed emergency word list: what the patient denies must not end the call, what they report must be caught,
in Roman letters, Devanagari (what the listener often writes) and Tamil."""
import pytest

from app.engine import keywords as kw

DENIED = [
    "No, I don't have any chest pain", "I don't have a chest pain", "chest pain is not there", "I did not faint",
    "I never fainted", "I am not feeling breathless", "no chest pain or breathlessness",
    "na seene mein dard hai na saans phool rahi", "nahi nahi, dard ghutne mein hai seene mein nahi",
    "நெஞ்சு வலி எதுவும் இல்லை", "நெஞ்சு வலி ஒன்றும் இல்லை",
    "सीने में दर्द नहीं है", "सीने में कोई दर्द नहीं", "मुझे सांस की कोई तकलीफ नहीं है", "चेस्ट पेन नहीं है",
    "बेहोश नहीं हुई", "खांसी में खून नहीं आया", "छातीत दुखत नाही",
]

REPORTED = [
    ("सीने में दर्द हो रहा है", "chest_pain"), ("छाती में बहुत दर्द है", "chest_pain"), ("चेस्ट पेन हो रहा है", "chest_pain"),
    ("सीने में दर्द नहीं रुक रहा", "chest_pain"), ("seene mein dard hai na", "chest_pain"),
    ("I don't know why but I have chest pain", "chest_pain"), ("छातीत दुखतंय", "chest_pain"),
    ("सांस नहीं आ रही", "breathlessness"), ("साँस फूल रही है", "breathlessness"),
    ("I am not able to breathe", "breathlessness"), ("चक्कर आके गिर गई थी", "fainting"), ("मैं बेहोश हो गई", "fainting"),
    ("खांसी में खून आया", "blood_in_cough"),
]


@pytest.mark.parametrize("said", DENIED)
def test_a_denied_emergency_is_not_an_emergency(said):
    assert kw.detect_red_flags(said) == []


@pytest.mark.parametrize("said, flag", REPORTED)
def test_a_reported_emergency_is_caught(said, flag):
    assert flag in kw.detect_red_flags(said)


@pytest.mark.parametrize("said, flag", [("मेरी शुगर 300 आई है", "sugar_high"), ("शुगर 60 है", "sugar_low"),
                                        ("मेरी शुगर तीन सौ आई है", "sugar_high"), ("बीपी 190 आया है", "bp_high"),
                                        ("बी पी 80 है", "bp_low"), ("शुगर 120 है", None), ("बीपी की दो गोली ली", None)])
def test_spoken_readings_in_devanagari(said, flag):
    assert kw.reading_out_of_limits(said, None, {}) == flag


# Finale review gaps (13 Dec): each of these was missed by the fixed rule.
@pytest.mark.parametrize("said, flag", [
    ("shwas gheta yet nahi", "breathlessness"), ("श्वास घेता येत नाही", "breathlessness"),
    ("moochu vida mudiyala", "breathlessness"), ("மூச்சு விட முடியல", "breathlessness"),
    ("heart mein pain ho raha hai", "chest_pain"), ("my heart is hurting", "chest_pain"),
    ("pain in my heart", "chest_pain"), ("heart mein dard hai", "chest_pain"),
])
def test_review_gaps_in_the_red_flag_words_are_caught(said, flag):
    assert flag in kw.detect_red_flags(said)


@pytest.mark.parametrize("said", ["heart ki goli li", "heart ki dawai khatam ho gayi", "shwas theek hai",
                                  "heart ki goli li aur ghutne mein pain hai", "heart tablet and my knee pain"])
def test_heart_medicine_talk_is_not_an_emergency(said):
    assert kw.detect_red_flags(said) == []


@pytest.mark.parametrize("said, flag", [
    ("BP 180/110 hai", "bp_high"), ("bp 180/110", "bp_high"), ("BP 120/80 hai", None), ("बीपी 85/60 आया", "bp_low"),
    ("sugar 25 aaya", "sugar_low"), ("sugar 18 hai", "sugar_low"),
    ("sugar ki 2 goli bachi hai", None), ("sugar ki goli 10 bachi", None),
    ("sugar 20 goli bachi hai", None), ("sugar 25 tablets left", None), ("sugar 20 हैं गोली बची", None),
])
def test_review_gaps_in_readings(said, flag):
    assert kw.reading_out_of_limits(said, None, {}) == flag


def test_llm_note_for_the_family_has_no_links_and_is_bounded():
    from app.engine.call_engine import NOTE_MAX, safe_note
    assert safe_note("knee pain, see https://evil.example/x and www.spam.in now") == "knee pain, see and now"
    long = safe_note("dard " * 200)
    assert len(long) <= NOTE_MAX and long.endswith("…")
    assert safe_note("ghutne mein dard") == "ghutne mein dard"
