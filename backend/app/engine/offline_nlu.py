"""Offline keyword classifier: understands answers when no LLM can (no key, no internet, every model failed).

The brief's failure rule: "STT or LLM failure: switch to a fixed scripted question tree with yes/no prompts".
nlu.classify() uses this only when no LLM produced an answer at all; when a model answers "unclear", that stands.
Tests also use it in place of paid LLMs, which keeps the engine tests deterministic and free."""

import re

from rapidfuzz import fuzz

from app import locales
from app.schemas import MedInfo, NLUContext, NLUResult

from app.engine.keywords import (  # noqa: F401  (re-exported for tests)
    HUNDRED, NUM_WORDS, RED_FLAGS, THOUSAND, _find, _has, clauses, detect_red_flags, detect_slot, norm,
    parse_number, reading_out_of_limits,
)

# Self-correction markers: what comes after the last one is what the patient means.
CORRECTION_SPLIT = re.compile(r"\s(?:" + "|".join(locales.words("self_correction")) + r")\s", re.I)


def _clauses(text: str) -> list[str]:
    parts = []
    for c in clauses(text):
        split = [p.strip() for p in CORRECTION_SPLIT.split(" " + c + " ") if p.strip()]
        parts += split or [c]  # "nahi nahi" on its own is still an answer
    return parts or [""]


_TAG = re.compile(r"(?<![\w])(" + "|".join(locales.words("tag_after")) + r") (?:" + "|".join(locales.words("tag")) + r")(?![\w])")
YES_AT_START = locales.words("yes_at_start")


def _untag(c: str) -> str:
    """Drop the question tag "na" ("li hai na" = "I took it, didn't I"; "haan na" = "yes, of course"): not a "no"."""
    return _TAG.sub(r"\1", c)


def _yes_at(c: str, words) -> int:
    """Marathi "ho" (yes) counts only where a yes can stand, at the start: "ho ghetli", not "khatam ho gayi"."""
    i = _find(c, words)
    return max(i, 0) if c.split()[:1] and c.split()[0] in YES_AT_START else i


# --------------------------------------------------------------------------- vocab
YES = locales.words("yes")
# Agreement that's a clear "yes" to a question, but too vague to record a dose taken ("hmm" may mean "thinking").
SOFT_YES = locales.words("soft_yes")
NO = locales.words("no")
LATER = locales.words("later")
TAKEN = locales.words("taken")
PENDING = locales.words("pending")
UNSURE = locales.words("unsure")
# Hedges: "le li hogi, bahu deti hai", "I think so". Recording these as "taken" would be a guess.
HEDGE = locales.words("hedge")
# Said at the dose question, these mean the dose was missed even without a "no"
MISSED = locales.words("missed")
PARTIAL = locales.words("partial")
CORRECTION = locales.words("correction")
REASONS = locales.groups("reasons", ("side_effect", "forgot", "ran_out", "felt_fine"))
SYMPTOMS = locales.groups("symptoms", ("dizziness", "nausea", "stomach_pain", "headache", "weakness", "knee_pain",
                                       "poor_sleep", "low_appetite", "swelling", "palpitations"))
WELL_OK = locales.words("well_ok")
WELL_BAD = locales.words("well_bad")


def detect_symptoms(text: str) -> list[str]:
    t = norm(text)
    return [k for k, words in SYMPTOMS.items() if _has(t, words)]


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


DOSE_NO = [w for w in NO if w not in CORRECTION]  # "maine galat bola" is about the sentence, not the dose


def dose_status(text: str) -> str | None:
    """Status from the last clause that says one (patients self-correct mid-sentence). Takes the raw text:
    the punctuation marks the clauses."""
    t = norm(text)
    if _has(t, UNSURE) or _has(t, HEDGE):
        return None
    if _has(t, LATER):
        return "pending"
    for clause in reversed(_clauses(text)):
        c = _untag(norm(clause))
        if not c:
            continue
        if _has(c, PENDING):
            return "pending"
        if _has(c, PARTIAL):
            return "partial"
        if _has(c, DOSE_NO) or _has(c, MISSED):
            return "missed"
        if _has(c, TAKEN) or _yes_at(c, YES) >= 0:
            return "taken"
    return None


def yes_no(text: str, soft: bool = False) -> str | None:
    """soft=True also accepts "hmm"/"achha" (questions and read-back confirmations, never doses)."""
    t = norm(text)
    yes_words = YES + TAKEN + (SOFT_YES if soft else [])
    if _has(t, LATER):
        return "later"
    for clause in reversed(_clauses(text)):
        c = _untag(norm(clause))
        if not c:
            continue
        no_i, yes_i = _find(c, NO), _yes_at(c, yes_words)
        if no_i >= 0 and no_i >= yes_i:
            return "no"
        if yes_i >= 0:
            return "yes"
    return None


ALL_FINE = locales.words("all_fine")


def _about_current(text: str, ctx: NLUContext) -> str | None:
    """Only the clauses about the medicine being asked: "sugar wali le li, bp wali nahi" asked about the sugar
    tablet is "taken". None if every clause names a different medicine (attributing it would be a guess)."""
    if not ctx.medicines or ctx.current_medicine_id is None:
        return text
    kept = []
    for c in _clauses(text):
        mid, score = fuzzy_medicine(c, ctx.medicines)
        if score >= 0.8 and mid != ctx.current_medicine_id:
            continue
        kept.append(c)
    return ", ".join(kept) if kept else None


def classify_keywords(text: str, ctx: NLUContext) -> NLUResult:
    t = norm(text)
    flags = detect_red_flags(text)
    syms = list(dict.fromkeys(flags + detect_symptoms(t)))
    base = dict(symptoms=syms)
    if not t:
        return NLUResult(intent="unclear", confidence=0.0, **base)

    mid, mscore = fuzzy_medicine(t, ctx.medicines) if ctx.medicines else (None, 0.0)
    mid = mid if mscore >= 0.8 else None
    value = parse_number(t, ctx.language)

    if ctx.expect == "dose":
        if mid and mid != ctx.current_medicine_id and _has(t, CORRECTION) and dose_status(text):
            return NLUResult(intent="correction", medicine_id=mid, status=dose_status(text), confidence=0.85, **base)
        own = _about_current(text, ctx)
        st = dose_status(own) if own else None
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

    if ctx.expect in ("yes_no", "confirm", "same_reason", "emergency"):
        yn = yes_no(text, soft=True)
        if ctx.expect == "confirm" and value is not None and yn in (None, "no"):
            return NLUResult(intent="number", value=value, confidence=0.85, **base)  # "nahi, baarah"
        if mid and _has(t, CORRECTION):
            st = dose_status(text)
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
        yn = yes_no(text, soft=True)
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
    if syms:  # "seene mein dard nahi, bas thakaan": a symptom was said, so it is a concern
        return NLUResult(intent="concern", value=value, confidence=0.8, **base)
    if yes_no(text) == "no" and len(t.split()) <= 3:
        return NLUResult(intent="no", confidence=0.85, **base)
    if _has(t, ALL_FINE):
        return NLUResult(intent="no", confidence=0.85, **base)
    return NLUResult(intent="concern", value=value, confidence=0.8, **base)
