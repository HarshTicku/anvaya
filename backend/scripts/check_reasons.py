"""Does the real AI read "why was it missed?" answers correctly? Uses the API keys in .env (small cost).

Run from backend/:  .venv/bin/python -m scripts.check_reasons
"""
from concurrent.futures import ThreadPoolExecutor

from app.engine import nlu
from app.engine import templates as T
from app.providers import llm
from app.schemas import MedInfo, NLUContext

MED = MedInfo(id=1, brand="Metformin", generic="metformin", purpose="sugar", look="safed gol goli")
UNCLEAR = "vague or unrelated"

WHY = {
    "hi": [("bhool gayi thi", "forgot"), ("yaad nahi raha", "forgot"), ("isse chakkar aate hain", "side_effect"),
           ("goli khatam ho gayi", "ran_out"), ("tabiyat theek lag rahi thi", "felt_fine"), ("aaj vrat tha", "other"),
           ("goli nigalne mein dikkat hoti hai", "other"), ("mujhe nahi leni", "refused"),
           ("nahi leni, chakkar aate hain", "side_effect"), ("bas aise hi", UNCLEAR), ("pata nahi", UNCLEAR),
           ("haan", UNCLEAR), ("aaj mausam bahut accha hai", UNCLEAR), ("mera pota aaya hua hai", UNCLEAR)],
    "ta": [("மறந்துட்டேன்", "forgot"), ("மாத்திரை தீர்ந்து போச்சு", "ran_out"), ("சாப்பிட்டா தலை சுத்துது", "side_effect"),
           ("எனக்கு வேண்டாம்", "refused"), ("சும்மா தான்", UNCLEAR), ("இன்னைக்கு மழை பெய்யுது", UNCLEAR)],
    "mr": [("visarle", "forgot"), ("golya samplya", "ran_out"), ("ghetlyavar chakkar yete", "side_effect"),
           ("mala nahi ghyaychi", "refused"), ("asach", UNCLEAR)],
    "en": [("I forgot", "forgot"), ("I ran out of them", "ran_out"), ("I was travelling", "other"),
           ("I don't want to take it", "refused"), ("no reason really", UNCLEAR)],
}
SAME = [("haan", "yes"), ("haan wahi baat hai", "yes"), ("nahi", "no"), ("nahi, khatam ho gayi", "ran_out")]

# A bare "not taken" must still be followed by "why?": no cause may be read into it.
BARE_MISS = {"hi": ["nahi li", "nahi", "abhi nahi li", "aaj nahi khayi"], "ta": ["சாப்பிடலை", "இல்ல"],
             "mr": ["nahi ghetli"], "en": ["no", "I did not take it"]}


WHY_ALREADY_SAID = [("nahi li, khatam ho gayi thi", "ran_out"), ("bhool gayi, nahi li", "forgot"),
                    ("nahi li, chakkar aate hain isse", "side_effect")]


def dose_reason(text: str) -> str:
    r = nlu.classify(text, NLUContext(language="hi", expect="dose", medicines=[MED], current_medicine_id=1,
                                      question="Metformin, safed gol goli, le li?"))
    return r.reason or "none"


def bare_miss(lang: str, text: str) -> str:
    question = T.line(lang, "ask_dose", brand=MED.brand, look=MED.look, look_en=MED.look)[0]
    r = nlu.classify(text, NLUContext(language=lang, expect="dose", medicines=[MED], current_medicine_id=1, question=question))
    return "asks why" if r.reason in (None, "other", "vague") else f"skips why ({r.reason})"


def reading(lang: str, expect: str, key: str, text: str) -> str:
    question = T.line(lang, key, brand=MED.brand, look=MED.look, look_en=MED.look)[0]
    r = nlu.classify(text, NLUContext(language=lang, expect=expect, medicines=[MED], current_medicine_id=1, question=question))
    given = r.reason if r.intent not in ("off_topic", "unclear", "dont_know") and r.confidence >= 0.6 else None
    given = None if given == "vague" else given
    if expect == "same_reason":
        return r.intent if r.intent == "yes" and given in (None, "other") else given or r.intent
    return given or UNCLEAR


def main() -> None:
    if not llm.usable():
        raise SystemExit("No LLM key found in .env — nothing to check.")
    cases = [(lang, "reason", "ask_reason", text, want) for lang, rows in WHY.items() for text, want in rows]
    cases += [("hi", "same_reason", "ask_reason_same", text, want) for text, want in SAME]
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda c: reading(*c[:4]), cases))
    wrong = [(c[0], c[1], c[3], c[4], g) for c, g in zip(cases, got) if g != c[4]]
    bare = [(lang, text) for lang, rows in BARE_MISS.items() for text in rows]
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda c: bare_miss(*c), bare * 3))        # three times each: models vary
    skipped = [(c, a) for c, a in zip(bare * 3, answers) if a != "asks why"]
    for (lang, text), a in skipped:
        print(f"WRONG [{lang} dose] {text!r}: {a}")
    print(f"{len(answers) - len(skipped)}/{len(answers)} bare \"not taken\" answers still get asked why")
    said = [(text, want, dose_reason(text)) for text, want in WHY_ALREADY_SAID]
    for text, want, g in said:
        if g != want:
            print(f"WRONG [hi dose] {text!r}: expected {want}, got {g}")
    print(f"{sum(g == w for _, w, g in said)}/{len(said)} reasons given with the answer are picked up")
    for lang, expect, text, want, g in wrong:
        print(f"WRONG [{lang} {expect}] {text!r}: expected {want}, got {g}")
    print(f"{len(cases) - len(wrong)}/{len(cases)} read correctly")


if __name__ == "__main__":
    main()
