"""Understanding a family member's request with fixed rules (no LLM).

Used when no LLM is configured or every LLM failed, and in tests. It knows the few things the family voice
assistant can do: hear a summary, change stock / call times / medicine times / dose / alert limits, add or stop a
medicine, ring the patient now, and confirm or cancel. Anything else is "unclear" (never a guess).
"""
import difflib
import re

from app.schemas import CareAction, CareParse

YES = {"haan", "han", "haa", "ha", "yes", "yeah", "yep", "ok", "okay", "theek", "thik", "sure", "confirm", "ji", "bilkul",
       "karo", "kardo", "proceed", "go"}
NO = {"nahi", "nahin", "nai", "no", "nope", "cancel", "mat", "ruko", "rehne", "dont", "don't", "stop", "chhodo"}

SUMMARY = re.compile(r"\b(summary|haal|hal|kaisi|kaise|kaisa|how\s+(is|was|are|has)|how's|update|report|batao|bataao|bata\s+do|"
                     r"kya\s+hua|doing|sunao|status|overview|din\s+kaisa)\b")
WEEK = re.compile(r"\b(week|weekly|hafta|hafte|hafton|7\s*din|saat\s+din|last\s+few\s+days)\b")
MONTH = re.compile(r"\b(month|monthly|mahina|mahine|30\s*din|tees\s+din)\b")

MORNING = re.compile(r"\b(subah|subha|morning|savere|sawere|am)\b")
EVENING = re.compile(r"\b(shaam|sham|evening|raat|night|pm)\b")
CALL = re.compile(r"\b(call|calls|phone|ring|fone)\b")
RING_NOW = re.compile(r"\b(abhi|now|right\s+away|turant|immediately)\b")
REMOVE = re.compile(r"\b(band|bandh|stop|hata|hatao|hata\s+do|remove|delete|discontinue|chhod|nikal)\b")
ADD = re.compile(r"\b(add|jodo|jod\s+do|shuru|start|new|nayi|naya|likh\s+do|prescribe|prescribed|daal\s+do|dal\s+do)\b")
STOCK = re.compile(r"\b(goli|goliyan|goliya|golia|tablet|tablets|tabs|pills|pill|stock|strip|strips|refill|bachi|left|patta|patte)\b")
STOCK_ADD = re.compile(r"\b(refill|more|aur|extra|laaye|laye|le\s+aaya|le\s+aaye|kharid|kharidi|bought|plus|added|aa\s+gayi|aa\s+gaye)\b")
UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|ml|g|iu|units?)\b")
SUGAR = re.compile(r"\b(sugar|glucose|shugar)\b")
BP = re.compile(r"\b(bp|b\.p\.|blood\s+pressure|pressure)\b")
HIGH = re.compile(r"\b(max|maximum|upar|above|zyada|jyada|high|upper|over)\b")
LOW = re.compile(r"\b(min|minimum|neeche|niche|below|kam|low|lower|under)\b")
BOTH = re.compile(r"\b(dono|both|twice|do\s+baar|subah\s+(aur\s+)?shaam|morning\s+and\s+evening)\b")
ONLY = re.compile(r"\b(sirf|only|bas|just)\b")

NUM_WORDS = {"teen": 3, "chaar": 4, "char": 4, "paanch": 5, "panch": 5, "chhe": 6, "aath": 8, "nau": 9, "das": 10,
             "bees": 20, "tees": 30, "chalis": 40, "chaalis": 40, "pachas": 50, "pachaas": 50, "sau": 100,
             "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
             "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
             "fifty": 50, "sixty": 60, "ninety": 90, "hundred": 100}
STOP = {"ka", "ki", "ke", "ko", "kar", "karo", "do", "de", "dena", "the", "a", "an", "to", "for", "and", "aur", "mein", "me",
        "add", "new", "nayi", "naya", "dawai", "dawa", "medicine", "tablet", "goli", "please", "plz", "maa", "papa", "mummy",
        "her", "his", "their", "list", "jodo", "shuru", "start", "likh", "daal", "dal", "subah", "shaam", "morning",
        "evening", "raat", "night", "roz", "daily", "ek", "baar", "mg", "mcg", "prescribe", "prescribed", "doctor", "ne",
        "hai", "hain", "bhi", "also", "with", "wali", "wala", "se", "par", "pe", "on", "in", "at", "of", "is", "nahi"}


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
    m = re.search(r"\b(saade|sade|sawa|paune)\s+(\d{1,2})\b", t)
    if m:
        h = int(m.group(2))
        h, mins = {"saade": (h, 30), "sade": (h, 30), "sawa": (h, 15), "paune": (h - 1, 45)}[m.group(1)]
    else:
        m = re.search(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|baje|bajey|bje|o'clock|oclock)?\b", t)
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
        if RING_NOW.search(t) or re.search(r"\b(call|phone|ring)\s+(karo|kar\s+do|lagao|her|him|them)\b", t):
            return [CareAction(kind="ring_now")]
        return []

    if med:
        if REMOVE.search(t):
            return [CareAction(kind="remove_medicine", medicine_id=med.id)]
        unit = UNIT.search(t)
        if unit:
            return [CareAction(kind="set_dose", medicine_id=med.id, dose=f"{unit.group(1)} {unit.group(2)}")]
        if nums and (STOCK.search(t) or re.search(r"\b(kar\s+do|set|make|karo)\b", t)):
            kind = "add_stock" if STOCK_ADD.search(t) else "set_stock"
            return [CareAction(kind=kind, medicine_id=med.id, value=nums[0])]
        if BOTH.search(t):
            return [CareAction(kind="set_med_times", medicine_id=med.id, times=["morning", "evening"])]
        slot = slot_of(t)
        if slot:
            if ONLY.search(t):
                return [CareAction(kind="set_med_times", medicine_id=med.id, times=[slot])]
            if re.search(r"\b(bhi|also|too|add)\b", t):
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
    parts = [p for p in re.split(r"\b(?:aur|and|phir|then|also)\b|[;,]", t) if p.strip()]
    if len(parts) > 1:
        acts = [_clause(p.strip(), meds) for p in parts]
        if all(acts):
            return CareParse(intent="change", actions=[a for x in acts for a in x], confidence=0.8)
    acts = _clause(t, meds)
    if acts:
        return CareParse(intent="change", actions=acts, confidence=0.8)

    words = t.split()  # a short yes / no answers the question "shall I?"
    if len(words) <= 5 and not find_medicine(t, meds) and not numbers(t) and not SUMMARY.search(t):
        if NO.intersection(words) or "mat karo" in t or "rehne do" in t:
            return CareParse(intent="cancel", confidence=0.9)
        if YES.intersection(words) or "kar do" in t or "go ahead" in t:
            return CareParse(intent="confirm", confidence=0.9)

    if SUMMARY.search(t) or WEEK.search(t) or MONTH.search(t) or re.search(r"\b(aaj|today)\b", t):
        period = "month" if MONTH.search(t) else "week" if WEEK.search(t) else "today"
        return CareParse(intent="summary", period=period, confidence=0.85)
    return CareParse(intent="unclear")
