"""Understanding a family member's request with fixed rules (no LLM).

Used when no LLM is configured or every LLM failed, and in tests. It knows the few things the family voice
assistant can do: hear a summary, change stock / call times / medicine times / dose / alert limits, add or stop a
medicine, ring the patient now, and confirm or cancel. Anything else is "unclear" (never a guess).
"""
import difflib
import re

from app import locales
from app.schemas import CareAction, CareParse

def _words(key: str) -> list[str]:
    return list(dict.fromkeys(w for found in locales.table("assistant", "rules", key).values() for w in found))


def _mapping(key: str) -> dict:
    return {k: v for found in locales.table("assistant", "rules", key).values() for k, v in found.items()}


def _any(key: str) -> str:
    return "(?:" + "|".join(_words(key)) + ")"


def _rx(key: str) -> re.Pattern:
    return re.compile(rf"\b{_any(key)}\b")


YES = set(_words("yes"))
NO = set(_words("no"))
SUMMARY, WEEK, MONTH = _rx("summary"), _rx("week"), _rx("month")
MORNING, EVENING = _rx("morning"), _rx("evening")
CALL, RING_NOW, REMOVE, ADD = _rx("call"), _rx("ring_now"), _rx("remove"), _rx("add")
STOCK, STOCK_ADD = _rx("stock"), _rx("stock_add")
UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|ml|g|iu|units?)\b")
SUGAR, BP, HIGH, LOW = _rx("sugar"), _rx("bp"), _rx("high"), _rx("low")
BOTH, ONLY, TODAY, AS_WELL = _rx("both"), _rx("only"), _rx("today"), _rx("as_well")
CALL_VERB = re.compile(rf"\b(?:call|phone|ring)\s+{_any('call_verbs')}\b")
SET_VERB = _rx("set_verbs")
SPLIT = re.compile(rf"\b{_any('split')}\b|[;,]")
TIME_PREFIXES = _mapping("time_prefixes")   # "saade 8" -> 8:30, "paune 9" -> 8:45
PREFIXED_TIME = re.compile(r"\b(" + "|".join(TIME_PREFIXES) + r")\s+(\d{1,2})\b")
CLOCK_TIME = re.compile(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|" + "|".join(_words("oclock")) + r")?\b")
NUM_WORDS = _mapping("numbers")
STOP = set(_words("stop_words")) | {"mg", "mcg"}
CANCEL_PHRASES, CONFIRM_PHRASES = _words("cancel_phrases"), _words("confirm_phrases")


def norm(text: str) -> str:
    t = (text or "").lower().replace("’", "'")
    t = re.sub(r"[^\w\s:.'+]", " ", t)
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)  # keep decimals and 9.30, drop sentence dots
    return re.sub(r"\s+", " ", t).strip()


def numbers(t: str) -> list[float]:
    out = [float(n) for n in re.findall(r"\b\d+(?:\.\d+)?\b", t)]
    out += [float(NUM_WORDS[w]) for w in t.split() if w in NUM_WORDS]
    return out


def find_medicine(t: str, meds) -> object | None:
    words = t.split()
    for m in meds:
        names = {n.lower() for n in [m.brand, m.generic, *(m.aliases or [])] if n}
        if any(re.search(rf"\b{re.escape(n)}\b", t) for n in names):
            return m
        for w in words:
            if len(w) >= 5 and difflib.get_close_matches(w, list(names), n=1, cutoff=0.82):
                return m
    return None


def parse_time(t: str, slot: str | None) -> str | None:
    """'9 baje', '9:30', 'saade 8', 'sawa 7', 'paune 9', '21:00', '8 pm' -> 'HH:MM'."""
    m = PREFIXED_TIME.search(t)
    if m:
        offset, mins = TIME_PREFIXES[m.group(1)]
        h = int(m.group(2)) + offset
    else:
        m = CLOCK_TIME.search(t)
        if not m or not (m.group(2) or m.group(3) or slot):
            return None
        h, mins = int(m.group(1)), int(m.group(2) or 0)
        if m.group(3) == "pm" and h < 12:
            h += 12
        elif m.group(3) == "am" and h == 12:
            h = 0
    if slot == "evening" and h < 12 and "am" not in t.split():
        h += 12
    if not (0 <= h <= 23 and 0 <= mins <= 59):
        return None
    return f"{h:02d}:{mins:02d}"


def slot_of(t: str) -> str | None:
    if MORNING.search(t) and not EVENING.search(t):
        return "morning"
    if EVENING.search(t) and not MORNING.search(t):
        return "evening"
    return None


def _new_name(t: str) -> str | None:
    """The new medicine's name: the first word that isn't a command word, number, unit or time word."""
    for w in t.split():
        if w in STOP or w in NUM_WORDS or re.fullmatch(r"[\d.:]+|mg|mcg|ml|iu|units?|\d+mg", w) or len(w) < 4:
            continue
        if YES.intersection({w}) or NO.intersection({w}):
            continue
        return w.capitalize()
    return None


def _clause(t: str, meds) -> list[CareAction]:
    med = find_medicine(t, meds)
    nums = numbers(t)

    if SUGAR.search(t) or BP.search(t):
        if nums and (HIGH.search(t) or LOW.search(t)):
            which = "max" if HIGH.search(t) else "min"
            key = f"{'sugar' if SUGAR.search(t) else 'bp_sys'}_{which}"
            return [CareAction(kind="set_limit", limit=key, value=nums[0])]
        return []

    if CALL.search(t) and not med:
        slot = slot_of(t)
        hhmm = parse_time(t, slot)
        if slot and hhmm:
            return [CareAction(kind="set_call_time", slot=slot, time=hhmm)]
        if RING_NOW.search(t) or CALL_VERB.search(t):
            return [CareAction(kind="ring_now")]
        return []

    if med:
        if REMOVE.search(t):
            return [CareAction(kind="remove_medicine", medicine_id=med.id)]
        unit = UNIT.search(t)
        if unit:
            return [CareAction(kind="set_dose", medicine_id=med.id, dose=f"{unit.group(1)} {unit.group(2)}")]
        if nums and (STOCK.search(t) or SET_VERB.search(t)):
            kind = "add_stock" if STOCK_ADD.search(t) else "set_stock"
            return [CareAction(kind=kind, medicine_id=med.id, value=nums[0])]
        if BOTH.search(t):
            return [CareAction(kind="set_med_times", medicine_id=med.id, times=["morning", "evening"])]
        slot = slot_of(t)
        if slot:
            if ONLY.search(t):
                return [CareAction(kind="set_med_times", medicine_id=med.id, times=[slot])]
            if AS_WELL.search(t):
                return [CareAction(kind="set_med_times", medicine_id=med.id,
                                   times=sorted(set(med.times or []) | {slot}, key=["morning", "evening"].index))]
            return [CareAction(kind="set_med_times", medicine_id=med.id, times=[slot])]
        return []

    if ADD.search(t):
        name = _new_name(t)
        if not name:
            return []
        unit = UNIT.search(t)
        times = ["morning", "evening"] if BOTH.search(t) else [slot_of(t) or "morning"]
        return [CareAction(kind="add_medicine", name=name, dose=f"{unit.group(1)} {unit.group(2)}" if unit else None, times=times)]
    return []


def parse(text: str, meds) -> CareParse:
    t = norm(text)
    if not t:
        return CareParse(intent="unclear")
    # Several requests in one breath ("Amlodipine band karo aur Telmisartan add karo"): only if every part parses.
    parts = [p for p in SPLIT.split(t) if p.strip()]
    if len(parts) > 1:
        acts = [_clause(p.strip(), meds) for p in parts]
        if all(acts):
            return CareParse(intent="change", actions=[a for x in acts for a in x], confidence=0.8)
    acts = _clause(t, meds)
    if acts:
        return CareParse(intent="change", actions=acts, confidence=0.8)

    words = t.split()  # a short yes / no answers the question "shall I?"
    if len(words) <= 5 and not find_medicine(t, meds) and not numbers(t) and not SUMMARY.search(t):
        if NO.intersection(words) or any(p in t for p in CANCEL_PHRASES):
            return CareParse(intent="cancel", confidence=0.9)
        if YES.intersection(words) or any(p in t for p in CONFIRM_PHRASES):
            return CareParse(intent="confirm", confidence=0.9)

    if SUMMARY.search(t) or WEEK.search(t) or MONTH.search(t) or TODAY.search(t):
        period = "month" if MONTH.search(t) else "week" if WEEK.search(t) else "today"
        return CareParse(intent="summary", period=period, confidence=0.85)
    return CareParse(intent="unclear")
