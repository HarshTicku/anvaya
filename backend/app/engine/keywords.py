"""Fixed rules the app keeps on purpose (everything else is understood by the LLM chain in nlu.py):
- emergency safety net: red-flag phrases and out-of-range sugar/BP readings, checked on every answer
  so an emergency is never missed because of a mistranscription or an LLM hiccup;
- number words, so Anvaya can say a count back ("Das goliyan");
- spotting "subah"/"shaam" in a correction.
The words themselves are in app/locales/<code>.yaml, under vocab."""
import re
from functools import lru_cache

from app import locales

# --------------------------------------------------------------------------- helpers

# Devanagari through Sinhala: Tamil, Bengali, Telugu, Kannada, Malayalam, Gujarati, Gurmukhi, Odia included
INDIC = "\u0900-\u0dff"


def norm(text: str) -> str:
    t = (text or "").lower()
    t = t.replace("ँ", "ं").replace("़", "")  # chandrabindu -> anusvara, drop nukta: साँस = सांस
    t = re.sub(r"['’`]", "", t)  # "can't" -> "cant", so it matches the vocabulary (which goes through norm too)
    t = re.sub(rf"[^\w\s{INDIC}/]", " ", t)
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
        if re.search(f"[{INDIC}]", w):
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
RED_FLAG_KINDS = ("chest_pain", "breathlessness", "fainting", "confusion", "blood_in_cough")
RED_FLAGS = locales.groups("red_flags", RED_FLAG_KINDS)
# (body words, symptom words): both within PAIR_WINDOW words of each other in one clause
_PAIRS = {kind: (locales.words("red_flag_pairs", kind, "body"), locales.words("red_flag_pairs", kind, "symptom"))
          for kind in RED_FLAG_KINDS}
RED_FLAG_PAIRS = {kind: pair for kind, pair in _PAIRS.items() if pair[0] and pair[1]}
PAIR_WINDOW = 4
# "blood pressure", "blood test", "khoon ki jaanch": not blood in a cough
BODY_NOT_BEFORE = tuple(locales.words("body_not_before"))
POSSESSIVE = locales.words("possessive")


def _not_body(toks: list[str], end: int) -> bool:
    """The body word is part of "blood pressure" / "khoon ki jaanch", not a body part."""
    nxt = toks[end:end + 2]
    if nxt and nxt[0] in POSSESSIVE:
        nxt = nxt[1:]
    return bool(nxt) and nxt[0].startswith(BODY_NOT_BEFORE)


# A plain "not" right after the symptom, ending the clause: "seene mein dard nahi hai", "நெஞ்சு வலி இல்லை",
# "saans ki takleef nahi". Not "dard nahi ruk raha" (won't stop) or "saans aa nahi rahi" (isn't coming), and not
# "seene mein dard hai isliye goli nahi", where the "nahi" is about the tablet: those stay red flags.
_NEG_FILL = "|".join(locales.words("negation", "fill"))
_NEG_WORD = "|".join(locales.words("negation", "word"))
_NEG_AFTER = "|".join(locales.words("negation", "after"))
NEG_TAIL = re.compile("|".join(
    [rf"^(?:(?:{_NEG_FILL}) )*(?:{_NEG_WORD})(?: (?:{_NEG_AFTER}))*$"]
    + [f"^{rx}$" for rx in locales.words("negation", "tail_regex")]))
NEG_BEFORE = set(locales.words("negation", "before"))
NEG_BEFORE_PHRASES = tuple(locales.words("negation", "before_phrases"))
NEG_JOINERS = set(locales.words("negation", "joiners"))     # "no X or Y"
NEG_REPEATED = set(locales.words("negation", "repeated"))   # "na X na Y"
NEG_ARTICLES = set(locales.words("negation", "articles"))
# "Aapki baat samajh nahi aa rahi" means "I can't hear/understand you", not confusion
CONFUSION_NOT = locales.words("confusion_not")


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
    if start and toks[start - 1] in NEG_JOINERS and NEG_BEFORE & set(toks[:start]):
        return True  # "no chest pain or breathlessness"
    if start and toks[start - 1] in NEG_REPEATED and toks.count(toks[start - 1]) > 1:
        return True  # "na seene mein dard hai na saans phool rahi"
    before = [t for t in toks[max(0, start - 4):start] if t not in NEG_ARTICLES]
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


SUGAR_WORDS = locales.words("sugar")
BP_WORDS = locales.words("bp")
SLOT_WORDS = locales.groups("slots", ("morning", "evening"))

# --------------------------------------------------------------------------- numbers
NUM_WORDS: dict[str, int] = locales.mapping("numbers")
HUNDRED = set(locales.words("hundred"))
THOUSAND = set(locales.words("thousand"))
CONNECTORS = set(locales.words("connectors"))
# Words that only look like numbers in that language's answers ("do", "so" in English)
NUMBER_SKIP = {code: set(found) for code, found in locales.table("vocab", "number_skip").items()}

ZERO = locales.words("zero")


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
        if tok in NUMBER_SKIP.get(lang, ()):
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
        elif tok in HUNDRED and (found or lang != locales.BASE):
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
UNSURE_OR_ONGOING = locales.words("unsure_or_ongoing")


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
# ...unless it is the very next word ("sugar 25 aaya"): a dangerously low sugar must not pass as a tablet count.
# A tablet word nearby still makes it a count ("sugar 20 goli bachi hai" is 20 tablets left).
SUGAR_MIN_ADJACENT = 15
TABLET_COUNT_WORDS = locales.words("tablet_count")


def _reading_after(t: str, words, lang: str = "hi") -> tuple[float, bool] | None:
    """The first number in the 5 words after a reading word, and whether it came straight after it with no
    tablet word in those 5 words."""
    toks = t.split()
    for i in range(len(toks)):
        for w in words:
            wt = w.split()
            if toks[i:i + len(wt)] == wt:
                after = toks[i + len(wt): i + len(wt) + 5]
                v = parse_number(" ".join(after), lang, pick="first")
                if v is not None:
                    adjacent = bool(after) and parse_number(after[0], lang) == v
                    return v, adjacent and not _has(" ".join(after), TABLET_COUNT_WORDS)
    return None


def reading_out_of_limits(text: str, value: float | None, limits: dict) -> str | None:
    """Only a plausible number spoken right after 'sugar'/'BP' counts as a reading. "180/110" is read as
    systolic 180 (speech-to-text often writes BP with a slash)."""
    t = re.sub(r"(\d)\s*/\s*(\d)", r"\1 / \2", norm(text))
    if _has(t, SUGAR_WORDS):
        found = _reading_after(t, SUGAR_WORDS)
        v, adjacent = found if found else (None, False)
        if v is not None and (v >= READING_MIN["sugar"] or (adjacent and v >= SUGAR_MIN_ADJACENT)):
            if v > limits.get("sugar_max", 250):
                return "sugar_high"
            if v < limits.get("sugar_min", 70):
                return "sugar_low"
    if _has(t, BP_WORDS):
        found = _reading_after(t, BP_WORDS)
        v = found[0] if found else None
        if v is not None and v >= READING_MIN["bp"]:
            if v > limits.get("bp_sys_max", 160):
                return "bp_high"
            if v < limits.get("bp_sys_min", 90):
                return "bp_low"
    return None

