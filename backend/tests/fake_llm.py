"""TEST ONLY: offline stand-in for the LLM.

The app understands answers with LLMs only (app/engine/nlu.py). Tests can't call paid APIs, so this
keyword classifier (the old fast path) plays the LLM's role and keeps the engine tests deterministic."""

import re

from rapidfuzz import fuzz

from app.schemas import MedInfo, NLUContext, NLUResult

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


def _clauses(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"[,.;!?।]+|\.\.\.|\s-\s", text or "") if p.strip()]
    return parts or [""]


# --------------------------------------------------------------------------- vocab
YES = ["haan", "han", "haa", "ha", "haanji", "hanji", "ji haan", "ji", "bilkul", "theek hai", "thik hai", "bolo", "boliye",
       "chalo", "ho", "hoy", "yes", "yeah", "yep", "ok", "okay", "sure", "correct", "sahi", "sahi hai", "barobar",
       "ஆமா", "ஆமாம்", "சரி", "சொல்லுங்க", "aama", "aamam", "seri", "sari", "சரியா", "correct"]
# Agreement that's a clear "yes" to a question, but too vague to record a dose taken ("hmm" may mean "thinking").
SOFT_YES = ["hmm", "hm", "hmmm", "achha", "acha", "accha", "achchha", "acchha"]
NO = ["nahi", "nahin", "nai", "na", "nako", "no", "not", "never", "illai", "illa", "இல்லை", "இல்ல", "வேண்டாம்",
      "சாப்பிடல", "galat", "chukiche"]
LATER = ["baad mein", "baad me", "bad me", "abhi nahi", "thodi der", "thodi der baad", "nantar", "later",
         "not now", "busy", "அப்புறம்", "பிறகு", "aprom", "appuram", "apram"]
TAKEN = ["le li", "le liya", "leli", "lili", "lily", "li", "liya", "li thi", "kha li", "kha liya", "khayi", "khaa li", "ghetli", "ghetla",
         "ghetle", "took", "taken", "take it", "took it", "had it", "sapten", "saptten", "saapten",
         "சாப்பிட்டேன்", "போட்டுட்டேன்", "எடுத்துட்டேன்", "போட்டேன்", "சாப்டேன்"]
PENDING = ["abhi leta", "abhi leti", "abhi lunga", "abhi lungi", "le leta", "le leti", "le lunga", "le lungi",
           "abhi le", "abhi khata", "abhi khati", "will take", "taking now", "take now", "going to take", "atta ghete",
           "இப்போ சாப்பிடுறேன்", "சாப்பிடுறேன்", "இப்ப போடுறேன்", "ippo saapdaren"]
UNSURE = ["pata nahi", "pata nahin", "yaad nahi", "yaad nahin", "maloom nahi", "malum nahi", "don't know", "dont know",
          "not sure", "theriyala", "தெரியல", "தெரியாது", "mahit nahi", "athavat nahi"]
PARTIAL = ["ek hi", "aadhi", "adhi", "aadha", "half", "only one", "one only", "ardhi", "ekach", "பாதி", "ஒன்னு தான்", "ஒன்று மட்டும்"]
CORRECTION = ["nahi nahi", "nahin nahin", "galat", "maine galat", "actually", "sorry", "wait", "ruko", "matlab",
              "இல்லை இல்லை", "illa illa", "thamba", "nahi nahi nahi"]

REASONS = {
    "side_effect": ["chakkar", "ulti", "matli", "pet dard", "pet mein dard", "sir dard", "sar dard", "kamzori",
                    "ghabrahat", "side effect", "takleef hoti", "takleef", "jalan", "khujli", "dizzy", "dizziness",
                    "nausea", "vomit", "headache", "weak", "தலை சுத்து", "தலைசுற்றல்", "தலை சுற்று", "வாந்தி",
                    "குமட்டல்", "வயிறு வலி", "வயிற்று வலி", "தலைவலி", "சோர்வு", "malmal", "tras"],
    "forgot": ["bhool", "bhul", "yaad nahi", "yaad hi nahi", "dhyan nahi", "visar", "forgot", "forget", "மறந்து", "மறந்துட்டேன்", "marandhu"],
    "ran_out": ["khatam", "nahi thi", "nahi bachi", "nahi hai ghar", "sampli", "sample", "ran out", "finished", "over ho",
                "தீர்ந்து", "தீர்ந்துடுச்சு", "இல்லாம போச்சு", "theernthu"],
    "felt_fine": ["theek lag", "thik lag", "theek tha", "theek thi", "zaroorat nahi", "jarurat nahi", "achha lag",
                  "bara vatla", "felt fine", "feel fine", "felt okay", "felt good", "நல்லா இருந்தது", "தேவையில்லை", "nalla irundhuchu"],
}
SYMPTOMS = {
    "dizziness": ["chakkar", "dizzy", "dizziness", "sir ghoom", "sir ghoomta", "sar ghoom", "ghoomta", "தலை சுத்து", "தலைசுற்றல்", "தலை சுற்று"],
    "nausea": ["ulti", "matli", "nausea", "vomit", "வாந்தி", "குமட்டல்"],
    "stomach_pain": ["pet dard", "pet mein dard", "pet kharab", "acidity", "gas", "jalan", "stomach", "வயிறு வலி", "வயிற்று வலி", "pot dukh"],
    "headache": ["sir dard", "sar dard", "headache", "தலைவலி", "doke dukh"],
    "weakness": ["kamzori", "weak", "weakness", "thakaan", "சோர்வு", "ashakt"],
    "knee_pain": ["ghutne", "ghutna", "knee", "முட்டி", "gudghe"],
    "poor_sleep": ["neend nahi", "neend kam", "so nahi", "jhop nahi", "தூக்கம் இல்லை", "தூக்கம் வரல", "couldn't sleep"],
    "low_appetite": ["bhookh nahi", "bhook nahi", "bhookh kam", "bhuk nahi", "பசி இல்லை", "பசிக்கல", "no appetite"],
    "swelling": ["sujan", "soojan", "swelling", "வீக்கம்"],
    "palpitations": ["ghabrahat", "dhadkan", "palpitation", "படபடப்பு"],
}
WELL_OK = ["theek", "thik", "achha", "acchi", "achhi", "badhiya", "badiya", "bdiya", "badhia", "badia", "badhiyaa", "sahi", "fine", "good", "ok", "okay", "well",
           "changli", "chaangli", "bari", "nalla", "நல்லா", "பரவாயில்லை", "சரி", "நன்றாக"]
WELL_BAD = ["nahi", "nahin", "kam", "kharab", "bura", "buri", "problem", "takleef", "bad", "poor", "not", "illai",
            "இல்லை", "கம்மி", "சரியில்ல", "வரல", "bekar", "pareshan"]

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


def number_words(n: int, lang: str) -> str:
    n = int(n)
    if lang != "hi" or n <= 0 or n >= 1000:
        return str(n)
    parts = []
    if n >= 100:
        parts += [HI_1_99[n // 100 - 1], "sau"]
        n %= 100
    if n:
        parts.append(HI_1_99[n - 1])
    s = " ".join(parts)
    return s[:1].upper() + s[1:]


# --------------------------------------------------------------------------- detectors

def detect_red_flags(text: str) -> list[str]:
    t = norm(text)
    return [k for k, words in RED_FLAGS.items() if _has(t, words)]


def detect_symptoms(text: str) -> list[str]:
    t = norm(text)
    return [k for k, words in SYMPTOMS.items() if _has(t, words)]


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


def fuzzy_medicine(text: str, meds: list[MedInfo]) -> tuple[int | None, float]:
    t = norm(text)
    best_id, best = None, 0.0
    for m in meds:
        for cand in [m.brand, m.generic, m.purpose, m.look, *m.aliases]:
            c = norm(cand)
            if not c:
                continue
            if len(c) < 4:
                score = 100.0 if _has(t, [c]) else 0.0
            else:
                score = fuzz.partial_ratio(c, t) if len(t) >= len(c) else fuzz.ratio(c, t)
            if score > best:
                best_id, best = m.id, score
    return best_id, best / 100


def dose_status(text: str) -> str | None:
    """Status from the last clause (patients self-correct mid-sentence)."""
    t = norm(text)
    if _has(t, UNSURE):
        return None
    if _has(t, LATER):
        return "pending"
    for clause in reversed(_clauses(text)):
        c = norm(clause)
        if not c:
            continue
        if _has(c, PENDING):
            return "pending"
        if _has(c, PARTIAL):
            return "partial"
        if _has(c, NO):
            return "missed"
        if _has(c, TAKEN) or _has(c, YES):
            return "taken"
    return None


def yes_no(text: str, soft: bool = False) -> str | None:
    """soft=True also accepts "hmm"/"achha" (questions and read-back confirmations, never doses)."""
    t = norm(text)
    yes_words = YES + TAKEN + (SOFT_YES if soft else [])
    if _has(t, LATER):
        return "later"
    for clause in reversed(_clauses(text)):
        c = norm(clause)
        if not c:
            continue
        no_i, yes_i = _find(c, NO), _find(c, yes_words)
        if no_i >= 0 and no_i >= yes_i:
            return "no"
        if yes_i >= 0:
            return "yes"
    return None


# --------------------------------------------------------------------------- classifier

def classify_keywords(text: str, ctx: NLUContext) -> NLUResult:
    t = norm(text)
    flags = detect_red_flags(t)
    syms = list(dict.fromkeys(flags + detect_symptoms(t)))
    base = dict(symptoms=syms)
    if not t:
        return NLUResult(intent="unclear", confidence=0.0, **base)

    mid, mscore = fuzzy_medicine(t, ctx.medicines) if ctx.medicines else (None, 0.0)
    mid = mid if mscore >= 0.8 else None
    value = parse_number(t, ctx.language)

    if ctx.expect == "dose":
        st = dose_status(t)
        if mid and _has(t, CORRECTION) and st:
            return NLUResult(intent="correction", medicine_id=mid, status=st, confidence=0.85, **base)
        if st:
            intent = {"taken": "taken", "missed": "not_taken", "partial": "partial", "pending": "pending"}[st]
            why = next((k for k, words in REASONS.items() if _has(t, words)), None) if st in ("missed", "partial") else None
            return NLUResult(intent=intent, medicine_id=mid or ctx.current_medicine_id, status=st, reason=why,
                             confidence=0.9, **base)
        if flags:
            return NLUResult(intent="concern", confidence=0.9, **base)
        return NLUResult(intent="unclear", status="unclear", confidence=0.3, **base)

    if ctx.expect in ("yes_no", "confirm", "same_reason"):
        if ctx.expect == "confirm" and value is not None and yes_no(t, soft=True) is None:
            return NLUResult(intent="number", value=value, confidence=0.85, **base)
        yn = yes_no(t, soft=True)
        if mid and _has(t, CORRECTION):
            st = dose_status(t)
            if st:
                return NLUResult(intent="correction", medicine_id=mid, status=st, confidence=0.85, **base)
        if yn:
            return NLUResult(intent=yn, confidence=0.9, **base)
        if flags:
            return NLUResult(intent="concern", confidence=0.9, **base)
        return NLUResult(intent="unclear", confidence=0.3, **base)

    if ctx.expect == "reason":
        for reason, words in REASONS.items():
            if _has(t, words):
                return NLUResult(intent="reason", reason=reason, confidence=0.85, **base)
        side = [s for s in syms if s not in ("poor_sleep", "low_appetite") and s not in RED_FLAGS]
        if side:  # any bodily complaint given as the reason = side effect
            return NLUResult(intent="reason", reason="side_effect", confidence=0.8, **base)
        if len(t.split()) >= 3:
            return NLUResult(intent="reason", reason="other", confidence=0.65, **base)
        return NLUResult(intent="unclear", confidence=0.4, **base)

    if ctx.expect == "since":
        return NLUResult(intent="reason", value=value, confidence=0.8, **base)

    if ctx.expect == "wellbeing":
        bad, ok = _find(t, WELL_BAD), _find(t, WELL_OK)
        if bad >= 0 or (syms and ok < 0):
            return NLUResult(intent="wellbeing", wellbeing_ok=False, confidence=0.85, **base)
        if ok >= 0:
            return NLUResult(intent="wellbeing", wellbeing_ok=True, confidence=0.85, **base)
        # "Bhookh theek hai?" — a plain "haan"/"ji"/"bilkul" is a fine answer too
        yn = yes_no(t, soft=True)
        if yn in ("yes", "no"):
            return NLUResult(intent="wellbeing", wellbeing_ok=(yn == "yes"), confidence=0.85, **base)
        return NLUResult(intent="unclear", confidence=0.4, **base)

    if ctx.expect == "number" and _has(t, UNSURE):
        return NLUResult(intent="dont_know", confidence=0.9, **base)
    if ctx.expect == "number":
        if value is not None:
            return NLUResult(intent="number", value=value, confidence=0.9, **base)
        return NLUResult(intent="unclear", confidence=0.3, **base)

    # concern
    if yes_no(t) == "no" and len(t.split()) <= 3:
        return NLUResult(intent="no", confidence=0.85, **base)
    if _has(t, ["bas", "kuch nahi", "nothing", "that's all", "athuthaan", "அவ்வளவுதான்", "vere onnum illa", "வேற ஒன்னும் இல்ல"]):
        return NLUResult(intent="no", confidence=0.85, **base)
    return NLUResult(intent="concern", value=value, confidence=0.8, **base)
