"""Every line Anvaya speaks. Lines are fixed templates (never LLM-generated) so the language and the safety
wording stay exactly as designed. The text lives in app/locales/<code>.yaml. Each entry: (text, english_gloss)."""
from app import locales

LINES: dict[str, dict[str, tuple[str, str]]] = {
    code: {key: tuple(pair) for key, pair in lines.items()} for code, lines in locales.table("lines").items()
}

KEYS = list(LINES[locales.BASE].keys())

# Spoken the instant the patient stops talking, while the reply is being prepared (masks latency).
# Neutral sounds only: they play BEFORE the reply is known (could be a red flag), so never "theek hai"/"okay".
ACKS = locales.table("acks")

# Spoken to a caregiver by the urgent call: the red-flag kind (see keywords.RED_FLAGS) in each language.
SYMPTOM_WORD = locales.table("words", "symptom")
RELATION_WORD = locales.table("words", "relation")
SLOT_WORD = locales.table("words", "slot")
STATUS_WORD = locales.table("words", "status")


class _Safe(dict):
    def __missing__(self, key):
        return ""


def line(lang: str, key: str, **kw) -> tuple[str, str]:
    table = LINES.get(lang, LINES["en"])
    text, en = table.get(key) or LINES["en"][key]
    return text.format_map(_Safe(kw)).strip(), en.format_map(_Safe(kw)).strip()


def time_words(lang: str, slot: str, hhmm: str) -> tuple[str, str]:
    h, m = map(int, hhmm.split(":"))
    h12 = h % 12 or 12
    mins = f":{m:02d}" if m else ""
    en = f"{'morning' if slot == 'morning' else 'evening'} at {h12}{mins} {'am' if h < 12 else 'pm'}"
    local = locales.ALL.get(lang, {}).get("time")
    if not local:
        return en, en
    return local["format"].format(slot=local[slot if slot == "morning" else "evening"], time=f"{h12}{mins}"), en


def close_time_words(lang: str, slot: str, hhmm: str) -> tuple[str, str]:
    """Time words for the goodbye line. Shared by the engine and TTS warm-up so the cached audio matches."""
    words, en = time_words(lang, slot, hhmm)
    if lang != "en":  # starts a sentence in hi/mr ("Shaam 8 baje phir baat karenge")
        words = words[:1].upper() + words[1:]
    return words, en
