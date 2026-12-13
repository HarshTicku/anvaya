"""Fixed rules the app keeps: emergency safety net, readings, templates."""
import pytest

from app.engine import keywords as kw
from app.engine import templates
from app.schemas import MedInfo, NLUContext

MEDS = [
    MedInfo(id=1, brand="Metformin", generic="metformin", purpose="sugar", look="safed gol goli",
            aliases=["metphormin", "sugar wali", "sugar ki goli"]),
    MedInfo(id=2, brand="Amlodipine", generic="amlodipine", purpose="BP", look="chhoti peeli goli",
            aliases=["bp wali", "amlo"]),
    MedInfo(id=3, brand="Thyroxine", generic="levothyroxine", purpose="thyroid", look="chhoti gulabi goli",
            aliases=["thyroid wali"]),
]


def ctx(expect, lang="hi"):
    return NLUContext(language=lang, expect=expect, medicines=MEDS, current_medicine_id=1)


@pytest.mark.parametrize("text,lang,n", [
    ("das", "hi", 10), ("ek sau chaalees", "hi", 140), ("pathu", "ta", 10), ("பத்து", "ta", 10),
    ("140", "hi", 140), ("das goliyan hain", "hi", 10), ("twelve", "en", 12), ("pandrah", "hi", 15),
])
def test_parse_number(text, lang, n):
    assert kw.parse_number(text, lang) == n


def test_parse_number_none():
    assert kw.parse_number("pata nahi", "hi") is None


def test_red_flags():
    assert kw.detect_red_flags("seene mein dard ho raha hai") == ["chest_pain"]
    assert kw.detect_red_flags("மூச்சு வாங்குது") == ["breathlessness"]
    assert kw.detect_red_flags("neend theek aayi") == []
    assert kw.detect_red_flags("saans phool rahi hai") == ["breathlessness"]


def test_reading_out_of_limits():
    limits = {"sugar_max": 250, "sugar_min": 70, "bp_sys_max": 160, "bp_sys_min": 90}
    assert kw.reading_out_of_limits("sugar 320 aaya", 320, limits) == "sugar_high"
    assert kw.reading_out_of_limits("sugar 120 aaya", 120, limits) is None
    assert kw.reading_out_of_limits("bp 190 hai", 190, limits) == "bp_high"


def test_templates():
    assert templates.line("hi", "ask_dose", brand="Metformin", look="safed gol goli")[0] == "Metformin, safed gol goli, le li?"
    for lang in ("hi", "ta", "mr", "en"):
        for key in templates.KEYS:
            assert key in templates.LINES[lang], (lang, key)

