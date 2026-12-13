"""Fixed rules the app keeps on purpose (everything else is understood by the LLM chain in nlu.py):
- emergency safety net: red-flag phrases and out-of-range sugar/BP readings, checked on every answer
  so an emergency is never missed because of a mistranscription or an LLM hiccup;
- number words, so Anvaya can say a count back ("Das goliyan");
- spotting "subah"/"shaam" in a correction."""
import re
from functools import lru_cache

# --------------------------------------------------------------------------- helpers

def norm(text: str) -> str:
    t = (text or "").lower()
    t = t.replace("ँ", "ं").replace("़", "")  # chandrabindu -> anusvara, drop nukta: साँस = सांस
    t = re.sub(r"['’`]", "", t)  # "can't" -> "cant", so it matches the vocabulary (which goes through norm too)
    t = re.sub(r"[^\w\s஀-௿ऀ-ॿ/]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


@lru_cache(maxsize=4096)
def _norm_word(w: str) -> str:
    return norm(w)


def _has(text: str, words) -> bool:
    return _find(text, words) >= 0


def _find(text: str, words) -> int:
    """Return last match position of any phrase (word-bounded for latin script), -1 if none."""
    best = -1
    for w in words:
        w = _norm_word(w)
        if not w:
            continue
        if re.search(r"[஀-௿ऀ-ॿ]", w):
            i = text.rfind(w)
        else:
            m = None
            for m in re.finditer(r"(?<![\w])" + re.escape(w) + r"(?![\w])", text):
                pass
            i = m.start() if m else -1
        best = max(best, i)
    return best


def clauses(text: str) -> list[str]:
    """Split raw text (before norm, which drops punctuation) into clauses."""
    parts = [p.strip() for p in re.split(r"[,.;!?।]+|\s-\s", text or "") if p.strip()]
    return parts or [""]


# Red flags. Every word is a stem: "phool" matches "phoolti", "faint" matches "fainted", "நெஞ்சு" matches "நெஞ்சுல".
# A flag is raised by a fixed phrase, or by a body word and a symptom word close together in one clause
# ("chhati bhaari lag rahi hai", "blood when I cough"), unless the clause plainly says it is NOT there
# ("seene mein dard nahi hai", "no chest pain"). When in doubt it stays a red flag: a false alarm costs a
# call back, a missed one can cost a life.
RED_FLAGS = {
    "chest_pain": ["seene mein dard", "seene me dard", "sine mein dard", "seena dard", "chhati mein dard", "chhati me dard",
                   "chhaati mein dard", "chest pain", "chest me dard", "chest mein dard", "chhatit dukh", "நெஞ்சு வலி",
                   "நெஞ்சுவலி", "nenju vali", "nenju vazhi", "dil mein dard",
                   "सीने में दर्द", "सीना दर्द", "छाती में दर्द", "दिल में दर्द", "चेस्ट पेन", "चेस्ट में दर्द", "छातीत दुख"],
    "breathlessness": ["saans phool", "sans phool", "saans nahi aa", "saans nahin aa", "sans nahi aa", "saans nahi le",
                       "saans lene", "saans ki takleef", "saans fool", "saas phool", "breathless", "cant breathe",
                       "cannot breathe", "not able to breathe", "unable to breathe", "short of breath", "shortness of breath", "dham lag", "dham lagt",
                       "மூச்சு வாங்கு", "மூச்சு விட", "மூச்சு திணற", "மூச்சுத்திணறல்", "moochu vaang", "moochu vang",
                       "moochu thinar", "moochu muttu",
                       "सांस फूल", "सांस नहीं आ", "सांस नहीं ले", "सांस लेने", "सांस की तकलीफ", "दम लग"],
    "fainting": ["behosh", "chakkar aake gir", "chakkar khake gir", "chakkar aa ke gir", "gir padi", "gir pada", "faint",
                 "passed out", "pass out", "blacked out", "black out", "bhovli", "bhovla", "aankhon ke aage andhera",
                 "aankhon ke saamne andhera", "aankho ke aage andhera",
                 "बेहोश", "चक्कर आके गिर", "चक्कर खाके गिर", "चक्कर आ के गिर", "गिर पड़ी", "गिर पड़ा", "भोवळ", "மயக்க", "மயங்கி", "mayakkam", "mayangi"],
    "confusion": ["kuch samajh nahi aa raha", "samajh nahi aa raha", "kuch yaad nahi aa raha", "bhram", "confus",
                  "dimag kaam nahi", "dimaag kaam nahi", "समझ नहीं आ रहा", "कुछ याद नहीं आ रहा", "दिमाग काम नहीं", "cant think", "cannot think", "குழப்பம்", "kuzhappam"],
    "blood_in_cough": ["khansi mein khoon", "khansi me khoon", "khoon aaya", "khoon aa raha", "khoon nikla", "khoon nikal",
                       "khoon ki ulti", "blood in cough", "coughing blood", "cough blood", "blood in my cough",
                       "coughing up blood", "खांसी में खून", "खून आया", "खून आ रहा", "खून निकल", "खून की उल्टी", "இருமலில் ரத்தம்", "ரத்தம் வருது", "ரத்தம் வந்தது", "raththam varudhu"],
}
# (body words, symptom words): both within PAIR_WINDOW words of each other in one clause
RED_FLAG_PAIRS = {
    "chest_pain": (["seena", "seene", "sine", "seeney", "chhati", "chhaati", "chati", "chaati", "chhatit", "chest",
                    "nenju", "நெஞ்சு", "सीने", "सीना", "छाती", "चेस्ट"],
                   ["dard", "dukh", "pain", "hurt", "vali", "vazhi", "வலி", "bhaari", "bhari", "jakad", "dabav",
                    "dabaav", "tight", "heavy", "pressure", "squeez", "दर्द", "दुख", "पेन", "भारी", "जकड", "दबाव"]),
    "breathlessness": (["saans", "sans", "saas", "swas", "shwas", "shvas", "dham", "breath", "moochu", "மூச்சு", "सांस", "दम"],
                       ["phool", "phul", "fool", "takleef", "dikkat", "tras", "problem", "difficult", "short", "hard",
                        "trouble", "pareshan", "kashta", "முட்டு", "திணற", "வாங்கு", "फूल", "तकलीफ", "दिक्कत", "परेशान"]),
    "blood_in_cough": (["khoon", "khun", "blood", "ratham", "raththam", "ரத்தம்", "खून"],
                       ["khansi", "khaansi", "cough", "thook", "balgam", "khokl", "irum", "இரும", "खांसी", "थूक", "बलगम", "खोकल"]),
}
PAIR_WINDOW = 4
# "blood pressure", "blood test", "khoon ki jaanch": not blood in a cough
BODY_NOT_BEFORE = ("pressure", "test", "sugar", "report", "check", "jaanch", "jach", "प्रेशर", "टेस्ट", "शुगर", "रिपोर्ट", "जांच")


def _not_body(toks: list[str], end: int) -> bool:
    """The body word is part of "blood pressure" / "khoon ki jaanch", not a body part."""
    nxt = toks[end:end + 2]
    if nxt[:1] == ["ki"]:
        nxt = nxt[1:]
    return bool(nxt) and nxt[0].startswith(BODY_NOT_BEFORE)


# A plain "not" right after the symptom, ending the clause: "seene mein dard nahi hai", "நெஞ்சு வலி இல்லை",
# "saans ki takleef nahi". Not "dard nahi ruk raha" (won't stop) or "saans aa nahi rahi" (isn't coming), and not
# "seene mein dard hai isliye goli nahi", where the "nahi" is about the tablet: those stay red flags.
_NEG_FILL = (r"koi|bilkul|ab|abhi|to|toh|bhi|zara|kuch|mein|me|कोई|बिलकुल|बिल्कुल|अब|अभी|तो|भी|जरा|कुछ|में|"
             r"எதுவும்|ஒன்றும்|ஒண்ணும்")
_NEG_WORD = r"nahi|nahin|nai|nhi|illa|illai|இல்லை|இல்ல|नहीं|नही|नाही"
_NEG_AFTER = (r"hai|he|hain|ho|hota|hoti|hua|hui|tha|thi|aahe|ahe|bilkul|ho raha|ho rahi|raha|rahi|rahe|aaya|aayi|aaye|"
              r"है|हैं|हूं|हो|होता|होती|हुआ|हुई|था|थी|बिलकुल|बिल्कुल|रहा|रही|आया|आई|आहे")
NEG_TAIL = re.compile(rf"^(?:(?:{_NEG_FILL}) )*(?:{_NEG_WORD})(?: (?:{_NEG_AFTER}))*$"
                      r"|^(?:is |was )?not (?:there|present)(?: at all| anymore)?$")
NEG_BEFORE = {"no", "without", "never"}
NEG_BEFORE_PHRASES = ("dont have", "do not have", "didnt have", "not having", "never had", "did not", "didnt",
                      "not feeling")
# "Aapki baat samajh nahi aa rahi" means "I can't hear/understand you", not confusion
CONFUSION_NOT = ["aapki baat", "aap kya", "phir se", "dobara", "awaaz", "aawaz", "sunai", "repeat", "kya bola",
                 "आपकी बात", "फिर से", "दोबारा", "आवाज", "सुनाई", "क्या बोला"]


def _stem_spans(toks: list[str], phrase: str) -> list[tuple[int, int]]:
    """Token spans where every word of the phrase starts the matching token (a stem match)."""
    words = phrase.split()
    k = len(words)
    return [(i, i + k) for i in range(len(toks) - k + 1)
            if all(toks[i + j].startswith(words[j]) for j in range(k))]


def _negated(toks: list[str], start: int, end: int) -> bool:
    if NEG_TAIL.search(" ".join(toks[end:])):
        return True
    if any(t in NEG_BEFORE for t in toks[max(0, start - 2):start]):
        return True
    if start and toks[start - 1] in ("or", "nor") and NEG_BEFORE & set(toks[:start]):
        return True  # "no chest pain or breathlessness"
    if start and toks[start - 1] in ("na", "ना") and toks.count(toks[start - 1]) > 1:
        return True  # "na seene mein dard hai na saans phool rahi"
    before = [t for t in toks[max(0, start - 4):start] if t not in ("a", "any", "the")]
    return " ".join(before).endswith(NEG_BEFORE_PHRASES)


def _flag_spans(toks: list[str], flag: str) -> tuple[list, list]:
    """(all matches, negated matches) of one red flag in one clause."""
    spans = [s for p in RED_FLAGS[flag] for s in _stem_spans(toks, _norm_word(p))]
    if flag in RED_FLAG_PAIRS:
        body, sym = RED_FLAG_PAIRS[flag]
        bi = [s for w in body for s in _stem_spans(toks, _norm_word(w))
              if not _not_body(toks, s[1])]
        si = [s for w in sym for s in _stem_spans(toks, _norm_word(w))]
        spans += [(min(a[0], b[0]), max(a[1], b[1])) for a in bi for b in si
                  if a != b and abs(a[0] - b[0]) <= PAIR_WINDOW]
    if flag == "confusion" and spans and _has(" ".join(toks), CONFUSION_NOT):
        return [], []
    # A match inside a longer negated one is negated too: "saans lene mein dikkat nahi hai"
    neg = [sp for sp in spans if _negated(toks, *sp)]
    return spans, [sp for sp in spans if any(n[0] <= sp[0] < n[1] for n in neg)]


def _flag_in_clause(toks: list[str], flag: str) -> bool:
    spans, neg = _flag_spans(toks, flag)
    return len(neg) < len(spans)


SUGAR_WORDS = ["sugar", "shugar", "glucose", "sakhar", "சுகர்", "சர்க்கரை", "शुगर", "सुगर", "ग्लूकोज", "साखर"]
BP_WORDS = ["bp", "b p", "blood pressure", "pressure", "பிபி", "பிரஷர்", "बीपी", "बी पी", "प्रेशर", "ब्लड प्रेशर"]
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
NUM_WORDS.update({  # Devanagari, enough for a sugar or BP reading ("तीन सौ", "एक सौ अस्सी")
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "बीस": 20,
    "तीस": 30, "चालीस": 40, "पचास": 50, "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90,
})
HUNDRED = {"सौ", "sau", "so", "hundred", "nooru", "நூறு", "shambhar", "shembhar"}
THOUSAND = {"hazaar", "hazar", "thousand", "aayiram", "ஆயிரம்", "hajar"}
EN_SKIP = {"do", "so", "na", "don"}
CONNECTORS = {"and", "aur", "ani", "aani", "um"}


ZERO = ["ek bhi nahi", "ek bhi nahin", "ek bhi nai", "ek bhi nahi bachi", "koi nahi bachi", "kuch nahi bacha",
        "sab khatam", "none", "zero", "nothing left", "not a single", "ek pan nahi", "ekhi nahi", "shunya", "sunya",
        "onnum illa", "onnum illai", "ஒன்னும் இல்ல", "ஒண்ணும் இல்ல", "ஒன்றும் இல்லை"]


def _number_groups(t: str, lang: str) -> list[float]:
    """Each separately spoken number, in order. Words compose only where speech does ("twenty five",
    "ek sau chaalees"); "das... nahi nahi baarah" is two numbers, 10 then 12."""
    groups: list[float] = []
    total, cur, found = 0, 0, False

    def close():
        nonlocal total, cur, found
        if found:
            groups.append(total + cur)
        total, cur, found = 0, 0, False

    for tok in t.split():
        if lang == "en" and tok in EN_SKIP:
            close()
            continue
        if found and tok in CONNECTORS:  # "two hundred and sixty", "ek sau aur bees"
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?", tok):
            close()
            v = float(tok)
            groups.append(int(v) if v == int(v) else v)
        elif tok in NUM_WORDS:
            v = NUM_WORDS[tok]
            if found and cur and not (cur >= 20 and cur % 10 == 0 and v < 10) and not (cur % 100 == 0 and cur and v < 100):
                close()
            cur += v
            found = True
        elif tok in HUNDRED and (found or lang != "en"):
            cur = max(cur, 1) * 100
            found = True
        elif tok in THOUSAND:
            total += max(cur, 1) * 1000
            cur = 0
            found = True
        else:
            close()
    close()
    return groups


def parse_number(text: str, lang: str, pick: str = "last") -> float | None:
    """The number the patient meant. pick="last": a patient who corrects themselves means the last one
    ("das... nahi nahi baarah" -> 12, "ek patta hai, das wala" -> 10). pick="first" for "sugar 180, BP 140"."""
    t = norm(text)
    if _has(t, ZERO):
        rest = t
        for z in ZERO:
            rest = re.sub(r"(?<![\w])" + re.escape(_norm_word(z)) + r"(?![\w])", " ", rest)
        if not _number_groups(rest, lang):
            return 0
    groups = _number_groups(t, lang)
    if not groups:
        return None
    return groups[0] if pick == "first" else groups[-1]


# --------------------------------------------------------------------------- detectors

# Answers to "is it happening now?" that contain a "no" word but do not mean no.
UNSURE_OR_ONGOING = ["pata nahi", "pata nahin", "maloom nahi", "samajh nahi", "nahi ruk", "nahi ja", "kam nahi", "gaya nahi",
                     "abhi bhi", "thoda", "shayad", "dont know", "not sure", "maybe", "still", "a little",
                     "पता नहीं", "मालूम नहीं", "समझ नहीं", "नहीं रुक", "नहीं जा", "अभी भी", "थोड़ा", "शायद",
                     "தெரியல", "தெரியவில்லை", "கொஞ்சம்", "mahit nahi", "thoda thoda"]


def unsure_or_ongoing(text: str) -> bool:
    return _has(norm(text), UNSURE_OR_ONGOING)


def negated_red_flags(text: str) -> set[str]:
    """Red flags the patient named only to deny them ("seene mein dard nahi hai")."""
    toks_by_clause = [norm(c).split() for c in clauses(text)]
    denied = {k for k in RED_FLAGS for toks in toks_by_clause if _flag_spans(toks, k)[1]}
    return denied - set(detect_red_flags(text))


def detect_red_flags(text: str) -> list[str]:
    toks_by_clause = [norm(c).split() for c in clauses(text)]
    return [k for k in RED_FLAGS if any(_flag_in_clause(toks, k) for toks in toks_by_clause)]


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
                v = parse_number(window, lang, pick="first")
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

