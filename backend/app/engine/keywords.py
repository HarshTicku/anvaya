"""Fixed rules the app keeps on purpose (everything else is understood by the LLM chain in nlu.py):
- emergency safety net: red-flag phrases and out-of-range sugar/BP readings, checked on every answer
  so an emergency is never missed because of a mistranscription or an LLM hiccup;
- number words, so Anvaya can say a count back ("Das goliyan");
- spotting "subah"/"shaam" in a correction."""
import re

# --------------------------------------------------------------------------- helpers

def norm(text: str) -> str:
    t = (text or "").lower()
    t = re.sub(r"[^\w\s஀-௿ऀ-ॿ/]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _has(text: str, words) -> bool:
    return _find(text, words) >= 0


def _find(text: str, words) -> int:
    """Return last match position of any phrase (word-bounded for latin script), -1 if none."""
    best = -1
    for w in words:
        if re.search(r"[஀-௿ऀ-ॿ]", w):
            i = text.rfind(w)
        else:
            m = None
            for m in re.finditer(r"(?<![\w])" + re.escape(w) + r"(?![\w])", text):
                pass
            i = m.start() if m else -1
        best = max(best, i)
    return best




RED_FLAGS = {
    "chest_pain": ["seene mein dard", "seene me dard", "sine mein dard", "seena dard", "chhati mein dard", "chhati me dard",
                   "chhaati mein dard", "chest pain", "chest me dard", "chest mein dard", "chhatit dukh", "நெஞ்சு வலி", "நெஞ்சுவலி", "nenju vali", "dil mein dard"],
    "breathlessness": ["saans phool", "sans phool", "saans nahi", "saans lene", "saans ki takleef", "saans fool",
                       "breathless", "breathing", "can't breathe", "shwas", "dham lag", "மூச்சு வாங்கு", "மூச்சு விட",
                       "மூச்சு திணற", "moochu", "மூச்சுத்திணறல்"],
    "fainting": ["behosh", "behoshi", "chakkar aake gir", "chakkar khake gir", "gir padi", "gir pada", "faint", "fainted",
                 "passed out", "bhovli", "மயக்கம்", "மயங்கி", "mayakkam"],
    "confusion": ["kuch samajh nahi aa raha", "samajh nahi aa raha", "kuch yaad nahi aa raha", "bhram", "confus",
                  "குழப்பம்", "kuzhappam"],
    "blood_in_cough": ["khansi mein khoon", "khansi me khoon", "khoon aaya", "khoon aa raha", "khoon nikla", "khoon nikal",
                       "khoon ki ulti", "blood in cough", "coughing blood", "cough blood", "blood in my cough",
                       "இருமலில் ரத்தம்", "ரத்தம் வருது", "ரத்தம் வந்தது", "raththam varudhu"],
}
SUGAR_WORDS = ["sugar", "shugar", "glucose", "sakhar", "சுகர்", "சர்க்கரை"]
BP_WORDS = ["bp", "b p", "blood pressure", "pressure", "பிபி", "பிரஷர்"]
SLOT_WORDS = {"morning": ["subah", "subha", "savere", "sakal", "morning", "காலை", "kaalai"],
              "evening": ["shaam", "sham", "raat", "sandhya", "evening", "night", "மாலை", "இரவு", "raathri"]}

# --------------------------------------------------------------------------- numbers
HI_1_99 = ("ek do teen chaar paanch chhah saat aath nau das gyaarah baarah terah chaudah pandrah solah satrah athaarah "
           "unnees bees ikkees baaees teis chaubees pachchees chhabbees sattaees atthaees untees tees ikattees battees "
           "tetees chauntees paintees chhattees saintees adtees untaalees chaalees iktaalees bayaalees tetaalees "
           "chavaalees paintaalees chhiyaalees saintaalees adtaalees unchaas pachaas ikyaavan baavan tirpan chauvan "
           "pachpan chhappan sattaavan atthaavan unsath saath iksath baasath tirsath chausath painsath chhiyaasath "
           "sadsath adsath unhattar sattar ikhattar bahattar tihattar chauhattar pachhattar chhihattar satattar "
           "athattar unaasi assi ikyaasi bayaasi tiraasi chauraasi pachaasi chhiyaasi sataasi athaasi navaasi nabbe "
           "ikyaanve baanve tiraanve chauraanve pachaanve chhiyaanve sattaanve atthaanve ninyaanve").split()
assert len(HI_1_99) == 99

NUM_WORDS: dict[str, int] = {w: i + 1 for i, w in enumerate(HI_1_99)}
NUM_WORDS.update({
    # Hindi spelling variants
    "char": 4, "panch": 5, "chhe": 6, "che": 6, "chah": 6, "gyarah": 11, "barah": 12, "pandra": 15, "solha": 16,
    "atharah": 18, "unnis": 19, "bis": 20, "pachees": 25, "pachis": 25, "chalis": 40, "chaalis": 40, "pachas": 50,
    "sath": 60, "nabbe": 90, "dus": 10, "teen": 3,
    # Marathi
    "don": 2, "pach": 5, "saha": 6, "daha": 10, "akra": 11, "bara": 12, "pandhra": 15, "vees": 20, "pannas": 50,
    # Tamil romanized
    "onnu": 1, "ondru": 1, "rendu": 2, "irandu": 2, "moonu": 3, "naalu": 4, "anju": 5, "aaru": 6, "ezhu": 7, "ettu": 8,
    "ombodhu": 9, "onbathu": 9, "pathu": 10, "padhu": 10, "padhinonnu": 11, "panirendu": 12, "padhinanju": 15,
    "irupathu": 20, "muppathu": 30, "naarpathu": 40, "aimbathu": 50,
    # Tamil script
    "ஒன்னு": 1, "ஒன்று": 1, "ரெண்டு": 2, "இரண்டு": 2, "மூணு": 3, "மூன்று": 3, "நாலு": 4, "நான்கு": 4, "அஞ்சு": 5,
    "ஐந்து": 5, "ஆறு": 6, "ஏழு": 7, "எட்டு": 8, "ஒன்பது": 9, "பத்து": 10, "பதினொன்னு": 11, "பன்னிரண்டு": 12,
    "பதினைந்து": 15, "இருபது": 20, "முப்பது": 30, "நாற்பது": 40, "ஐம்பது": 50,
    # English
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
})
HUNDRED = {"sau", "so", "hundred", "nooru", "நூறு", "shambhar", "shembhar"}
THOUSAND = {"hazaar", "hazar", "thousand", "aayiram", "ஆயிரம்", "hajar"}
EN_SKIP = {"do", "so", "na"}


def parse_number(text: str, lang: str) -> float | None:
    t = norm(text)
    m = re.search(r"\d+(?:\.\d+)?", t)
    if m:
        v = float(m.group())
        return int(v) if v == int(v) else v
    total, cur, found = 0, 0, False
    for tok in t.split():
        if lang == "en" and tok in EN_SKIP:
            continue
        if tok in NUM_WORDS:
            cur += NUM_WORDS[tok]
            found = True
        elif tok in HUNDRED and (found or lang != "en"):
            cur = max(cur, 1) * 100
            found = True
        elif tok in THOUSAND:
            total += max(cur, 1) * 1000
            cur = 0
            found = True
    return (total + cur) if found else None


# --------------------------------------------------------------------------- detectors

def detect_red_flags(text: str) -> list[str]:
    t = norm(text)
    return [k for k, words in RED_FLAGS.items() if _has(t, words)]


def detect_slot(text: str) -> str | None:
    t = norm(text)
    for slot, words in SLOT_WORDS.items():
        if _has(t, words):
            return slot
    return None


READING_MIN = {"sugar": 30, "bp": 50}  # below this a number is a tablet count, not a reading


def _reading_after(t: str, words, lang: str = "hi") -> float | None:
    toks = t.split()
    for i in range(len(toks)):
        for w in words:
            wt = w.split()
            if toks[i:i + len(wt)] == wt:
                window = " ".join(toks[i + len(wt): i + len(wt) + 5])
                v = parse_number(window, lang)
                if v is not None:
                    return v
    return None


def reading_out_of_limits(text: str, value: float | None, limits: dict) -> str | None:
    """Only a plausible number spoken right after 'sugar'/'BP' counts as a reading."""
    t = norm(text)
    if _has(t, SUGAR_WORDS):
        v = _reading_after(t, SUGAR_WORDS)
        if v is not None and v >= READING_MIN["sugar"]:
            if v > limits.get("sugar_max", 250):
                return "sugar_high"
            if v < limits.get("sugar_min", 70):
                return "sugar_low"
    if _has(t, BP_WORDS):
        v = _reading_after(t, BP_WORDS)
        if v is not None and v >= READING_MIN["bp"]:
            if v > limits.get("bp_sys_max", 160):
                return "bp_high"
            if v < limits.get("bp_sys_min", 90):
                return "bp_low"
    return None

