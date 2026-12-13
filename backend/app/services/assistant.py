"""The family's voice assistant on the dashboard.

A family member speaks (or types) a request. It is understood into a strict CareParse (an LLM if one is up,
fixed rules otherwise), every proposed change is validated against the patient's real data, and nothing is
changed until they confirm. Summaries are built only from recorded data with fixed sentences: no LLM writes
what the family hears, and nothing in them is medical advice.
"""
import logging
import re
from datetime import datetime, time, timedelta

from pydantic import ValidationError

from app import clock
from app.models import Alert, Medicine, Patient, Symptom
from app.providers import ProviderError, llm
from app.schemas import CareAction, CareParse, PatientPatch
from app.services import care_rules, report, scheduler, stock
from app.services.today import today_status

log = logging.getLogger("anvaya.assistant")
UNDERSTOOD = 0.6
LANGS = ("en", "hi")
LIMIT_RANGE = {"sugar_min": (40, 200), "sugar_max": (120, 600), "bp_sys_min": (60, 140), "bp_sys_max": (100, 260)}
LIMIT_NAME = {"en": {"sugar_min": "sugar alert below", "sugar_max": "sugar alert above",
                     "bp_sys_min": "BP alert below", "bp_sys_max": "BP alert above"},
              "hi": {"sugar_min": "sugar ka alert isse neeche", "sugar_max": "sugar ka alert isse upar",
                     "bp_sys_min": "BP ka alert isse neeche", "bp_sys_max": "BP ka alert isse upar"}}
SLOT_NAME = {"en": {"morning": "morning", "evening": "evening"}, "hi": {"morning": "subah", "evening": "shaam"}}
REASON = {"en": {"forgot": "forgetting", "side_effect": "a side effect", "ran_out": "running out", "felt_fine": "feeling fine",
                 "other": "another reason"},
          "hi": {"forgot": "bhool gaye", "side_effect": "side effect", "ran_out": "dawai khatam thi",
                 "felt_fine": "theek lag raha tha", "other": "koi aur wajah"}}
SYMPTOM_HI = {"dizziness": "chakkar", "headache": "sir dard", "knee_pain": "ghutne ka dard", "nausea": "ji machlana",
              "poor_sleep": "neend ki kami", "low_appetite": "bhookh kam", "tiredness": "thakaan", "fatigue": "thakaan",
              "back_pain": "kamar dard", "cough": "khaansi", "fever": "bukhaar", "swelling": "sujan"}
NOT_SYMPTOMS = {"concern", "note", "wellbeing_note", "side_effect"}


# ───────────────────────── understanding ─────────────────────────

def _prompt(p: Patient, meds: list[Medicine], text: str) -> str:
    rows = "\n".join(f"- id {m.id}: {m.brand} ({m.generic}) {m.dose}, taken {'+'.join(m.times or [])}, stock {m.stock}, "
                     f"also called {', '.join(m.aliases or []) or '-'}" for m in meds)
    return f"""A family member is talking to the dashboard of Anvaya, a medicine-reminder service for their elderly relative.
They may speak English, Hindi or Hinglish; speech-to-text may misspell words.
Patient: {p.name}. Call times: {p.call_times}. Alert limits: {p.limits}.
Patient's medicines:
{rows or '- none'}

Return ONLY JSON matching the schema.
- intent "summary": they ask how the patient is / what happened. period: today (default), week, or month.
- intent "change": they ask to change something. actions, one per change:
  set_stock (medicine_id, value = tablets now in hand) | add_stock (medicine_id, value = tablets added, e.g. a refill)
  | set_call_time (slot morning|evening, time HH:MM 24h) | set_med_times (medicine_id, times)
  | set_dose (medicine_id, dose like "10 mg") | add_medicine (name, dose, times, value = tablets in hand if said)
  | remove_medicine (medicine_id) | set_limit (limit sugar_min|sugar_max|bp_sys_min|bp_sys_max, value)
  | ring_now (call the patient right now).
- intent "confirm" / "cancel": a short yes / no to changes just proposed.
- intent "unclear": anything else, or if you are not sure.
Rules: medicine_id must be one of the ids above, never invented. "shaam"/"raat" = evening, "subah" = morning.
confidence 0..1, below 0.6 if unsure. Never guess.
They said: "{text}"
"""


def _valid(a: CareAction, meds: dict[int, Medicine]) -> CareAction | None:
    """Drop anything that doesn't fit the patient's real data. Returns a cleaned action or None."""
    med_kinds = {"set_stock", "add_stock", "set_med_times", "set_dose", "remove_medicine", "restore_medicine"}
    if a.kind in med_kinds and a.medicine_id not in meds:
        return None
    if a.kind in ("set_stock", "add_stock"):
        if a.value is None or not (0 if a.kind == "set_stock" else 1) <= a.value <= 2000:
            return None
        a.value = int(a.value)
    elif a.kind == "set_call_time":
        if a.slot is None or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", a.time or ""):
            return None
    elif a.kind == "set_med_times":
        if not a.times:
            return None
        a.times = sorted(set(a.times), key=["morning", "evening"].index)
    elif a.kind == "set_dose":
        a.dose = (a.dose or "").strip()[:40]
        if not a.dose:
            return None
    elif a.kind == "add_medicine":
        a.name = (a.name or "").strip()[:60]
        if len(a.name) < 2:
            return None
        a.times = a.times or ["morning"]
        a.value = int(a.value) if a.value and 0 < a.value <= 2000 else None
    elif a.kind == "set_limit":
        lo, hi = LIMIT_RANGE.get(a.limit or "", (None, None))
        if lo is None or a.value is None or not lo <= a.value <= hi:
            return None
        a.value = int(a.value)
    return a


def understand(db, p: Patient, text: str) -> CareParse:
    meds = [m for m in p.medicines if m.active]
    text = (text or "").strip()
    if not text:
        return CareParse(intent="unclear")
    parsed: CareParse | None = None
    if llm.available():
        try:
            parsed = CareParse.model_validate(llm.generate_json(_prompt(p, meds, text), CareParse, timeout=10.0))
        except (ProviderError, ValidationError, TypeError, ValueError) as e:
            log.info("assistant: LLM failed, using rules: %s", e)
    if parsed is None:
        parsed = care_rules.parse(text, meds)
    by_id = {m.id: m for m in meds}
    parsed.actions = [a for a in (_valid(x, by_id) for x in parsed.actions) if a]
    if parsed.confidence < UNDERSTOOD or (parsed.intent == "change" and not parsed.actions):
        return CareParse(intent="unclear")
    return parsed


# ───────────────────────── proposals ─────────────────────────

def _t12(hhmm: str) -> str:
    h, m = map(int, hhmm.split(":"))
    return f"{(h % 12) or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def _times(ts, lang="en") -> str:
    names = [SLOT_NAME[lang][t] for t in ts or []]
    return (" & " if lang == "en" else " aur ").join(names).capitalize() or "—"


def describe(p: Patient, a: CareAction, lang: str) -> dict:
    """A card for the UI (English) plus the short phrase Anvaya speaks (in lang)."""
    m = next((x for x in p.medicines if x.id == a.medicine_id), None)
    hi = lang == "hi"
    first = p.name.split()[0]
    if a.kind == "set_stock":
        n = int(a.value)
        return {"title": f"{m.brand} stock", "before": f"{m.stock} tablets", "after": f"{n} tablets",
                "say": f"{m.brand} ka stock {n} goli" if hi else f"{m.brand} stock to {n} tablets"}
    if a.kind == "add_stock":
        return {"title": f"{m.brand} refill", "before": f"{m.stock} tablets", "after": f"{m.stock + int(a.value)} tablets",
                "say": f"{m.brand} mein {int(a.value)} goli aur" if hi else f"add {int(a.value)} {m.brand} tablets"}
    if a.kind == "set_call_time":
        old = (p.call_times or {}).get(a.slot)
        return {"title": f"{a.slot.capitalize()} call", "before": _t12(old) if old else "—", "after": _t12(a.time),
                "say": f"{SLOT_NAME['hi'][a.slot]} ka call {_t12(a.time)}" if hi else f"{a.slot} call to {_t12(a.time)}"}
    if a.kind == "set_med_times":
        return {"title": f"When {m.brand} is taken", "before": _times(m.times), "after": _times(a.times),
                "say": f"{m.brand} {_times(a.times, 'hi').lower()}" if hi else f"{m.brand} in the {_times(a.times).lower()}"}
    if a.kind == "set_dose":
        return {"title": f"{m.brand} dose", "before": m.dose or "—", "after": a.dose,
                "warn": "Change a dose only if the doctor said so.",
                "say": f"{m.brand} ki dose {a.dose}" if hi else f"{m.brand} dose to {a.dose}"}
    if a.kind == "add_medicine":
        after = " · ".join(x for x in [a.dose, _times(a.times)] if x)
        return {"title": "New medicine", "before": "—", "after": f"{a.name} · {after}" if after else a.name,
                "warn": "Add how it looks in the editor, so Anvaya can describe it to them.",
                "say": f"nayi dawai {a.name}" if hi else f"add {a.name}"}
    if a.kind == "remove_medicine":
        return {"title": f"Stop {m.brand}", "before": _times(m.times), "after": "Stopped",
                "warn": "Only if the doctor said so. Anvaya will stop asking about it.",
                "say": f"{m.brand} band" if hi else f"stop {m.brand}"}
    if a.kind == "restore_medicine":
        return {"title": f"Bring back {m.brand}", "before": "Stopped", "after": _times(m.times),
                "say": f"{m.brand} wapas" if hi else f"bring back {m.brand}"}
    if a.kind == "set_limit":
        old = (p.limits or {}).get(a.limit)
        return {"title": LIMIT_NAME["en"][a.limit].capitalize(), "before": f"{old:g}" if old is not None else "—",
                "after": f"{a.value:g}", "say": f"{LIMIT_NAME['hi'][a.limit]} {a.value:g}" if hi else f"{LIMIT_NAME['en'][a.limit]} {a.value:g}"}
    if a.kind == "ring_now":  # an action, not a change: no "before"
        where = f"{first}'s phone" if p.call_channel == "phone" else f"{first}'s browser phone"
        return {"title": f"Call {first} now", "before": "", "after": f"Rings {where}",
                "say": f"{p.honorific} ko abhi call" if hi else f"call {first} now"}
    return {"title": a.kind, "before": "", "after": "", "say": a.kind}


def _join(parts: list[str], lang: str) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + (" aur " if lang == "hi" else " and ") + parts[-1]


def _proposal(p: Patient, cards: list[dict], lang: str) -> str:
    """The question before anything happens. A call is an action, so it isn't described as a change."""
    ring = any(c["action"]["kind"] == "ring_now" for c in cards)
    items = _join([c["say"] for c in cards if c["action"]["kind"] != "ring_now"], lang)
    first = p.name.split()[0]
    if lang == "hi":
        if not items:
            return f"Kya main abhi {p.honorific} ko call karoon?"
        return f"Main yeh badlav karungi: {items}" + (f", aur phir {p.honorific} ko call karungi" if ring else "") + ". Kar doon?"
    if not items:
        return f"Shall I call {first} now?"
    return f"I'll change {items}" + (f", and then call {first}" if ring else "") + ". Shall I go ahead?"


UNCLEAR = {
    "en": "Sorry, I didn't catch that. You can ask how they are, or say something like: set Amlodipine stock to 30.",
    "hi": "Maaf kijiye, main samajh nahi paayi. Aap pooch sakte hain 'aaj kaisi rahi?', ya boliye 'Amlodipine ka stock 30 kar do'.",
}


def respond(db, p: Patient, parsed: CareParse, lang: str) -> dict:
    """What to show and say for one request. Changes are only proposed here, never applied."""
    lang = lang if lang in LANGS else "en"
    if parsed.intent == "summary":
        s = summary(db, p, parsed.period or "today", lang)
        return {"intent": "summary", "reply": s["text"], "summary": s, "proposals": []}
    if parsed.intent == "change":
        # Changes first, the call last (it runs last too), so the question reads the way it will happen.
        actions = sorted(parsed.actions, key=lambda a: a.kind == "ring_now")
        cards = [{"action": a.model_dump(exclude_none=True), **describe(p, a, lang)} for a in actions]
        return {"intent": "change", "reply": _proposal(p, cards, lang), "proposals": cards}
    if parsed.intent in ("confirm", "cancel"):
        return {"intent": parsed.intent, "reply": "", "proposals": []}
    return {"intent": "unclear", "reply": UNCLEAR[lang], "proposals": []}


# ───────────────────────── applying ─────────────────────────

def apply(db, p: Patient, actions: list[CareAction], lang: str) -> dict:
    """Apply confirmed changes. Returns what was done, the reply, and the actions that would undo it."""
    from app.routers import calls as calls_router, patients as patients_router  # local: routers import services
    from fastapi import HTTPException

    lang = lang if lang in LANGS else "en"
    meds = {m.id: m for m in p.medicines}
    active = {i: m for i, m in meds.items() if m.active}
    done, undo, failed = [], [], []
    changed, rang = [], False  # what to say afterwards: the changes, then the call
    for a in sorted(actions, key=lambda x: x.kind == "ring_now"):  # ring last, after any changes
        a = _valid(a, active if a.kind != "restore_medicine" else meds)
        if a is None:
            failed.append("one change no longer fits the current data")
            continue
        card = describe(p, a, lang)
        m = meds.get(a.medicine_id)
        if a.kind in ("set_stock", "add_stock"):
            undo.append(CareAction(kind="set_stock", medicine_id=m.id, value=m.stock))
            m.stock = int(a.value) if a.kind == "set_stock" else m.stock + int(a.value)
        elif a.kind == "set_med_times":
            undo.append(CareAction(kind="set_med_times", medicine_id=m.id, times=list(m.times or ["morning"])))
            m.times = a.times
        elif a.kind == "set_dose":
            undo.append(CareAction(kind="set_dose", medicine_id=m.id, dose=m.dose or "-"))
            m.dose = a.dose
        elif a.kind == "remove_medicine":
            undo.append(CareAction(kind="restore_medicine", medicine_id=m.id))
            m.active = False
        elif a.kind == "restore_medicine":
            undo.append(CareAction(kind="remove_medicine", medicine_id=m.id))
            m.active = True
        elif a.kind == "add_medicine":
            new = Medicine(patient_id=p.id, brand=a.name, dose=a.dose or "", times=a.times, stock=int(a.value or 0))
            db.add(new)
            db.flush()
            undo.append(CareAction(kind="remove_medicine", medicine_id=new.id))
        elif a.kind == "set_call_time":
            old = (p.call_times or {}).get(a.slot)
            if old:
                undo.append(CareAction(kind="set_call_time", slot=a.slot, time=old))
            db.commit()
            patients_router.patch_patient(p.id, PatientPatch(call_times={**(p.call_times or {}), a.slot: a.time}), db)
        elif a.kind == "set_limit":
            old = (p.limits or {}).get(a.limit)
            if old is not None:
                undo.append(CareAction(kind="set_limit", limit=a.limit, value=old))
            db.commit()
            patients_router.patch_patient(p.id, PatientPatch(limits={**(p.limits or {}), a.limit: a.value}), db)
        elif a.kind == "ring_now":
            db.commit()
            try:
                calls_router.ring(p.id, None, db)
            except HTTPException as e:
                failed.append(str(e.detail))
                continue
            rang = True
        if a.kind != "ring_now":
            changed.append(card["say"])
        done.append(card)
    db.commit()
    db.refresh(p)
    said = _join(changed, lang)
    first = p.name.split()[0]
    if lang == "hi":
        parts = ([f"Ho gaya: {said}."] if said else []) + ([f"{p.honorific} ko call kar rahi hoon."] if rang else [])
        reply = " ".join(parts) or "Kuch nahi badla."
        reply += " Kuch badlav nahi ho paaye." if failed else ""
    else:
        parts = ([f"Done: {said}."] if said else []) + ([f"Calling {first} now."] if rang else [])
        reply = " ".join(parts) or "Nothing was changed."
        reply += " Some changes couldn't be made." if failed else ""
    return {"reply": reply, "done": done, "failed": failed, "undo": [u.model_dump(exclude_none=True) for u in undo]}


# ───────────────────────── summary ─────────────────────────

def _sym(name: str, lang: str) -> str:
    return SYMPTOM_HI.get(name, name.replace("_", " ")) if lang == "hi" else name.replace("_", " ")


def _times_word(n: int, lang: str) -> str:
    if lang == "hi":
        return "ek baar" if n == 1 else f"{n} baar"
    return "once" if n == 1 else "twice" if n == 2 else f"{n} times"


def _when(at, lang: str) -> str:
    today = clock.now().date()
    day = ("aaj" if lang == "hi" else "today") if at.date() == today else ("kal" if lang == "hi" else "tomorrow")
    t = _t12(at.strftime("%H:%M"))
    return f"{day} {t}" if lang == "hi" else f"{day} at {t}"


def summary(db, p: Patient, period: str, lang: str) -> dict:
    """A short, spoken-style summary built only from recorded data, with fixed sentences."""
    lang = lang if lang in LANGS else "en"
    hi = lang == "hi"
    who = p.honorific if hi else p.name.split()[0]
    lines: list[str] = []
    facts: dict = {"period": period}

    if period == "today":
        items = today_status(db, p.id)
        taken = sum(1 for i in items if i["status"] == "taken")
        missed = [i for i in items if i["status"] in ("missed", "partial")]
        pending = sum(1 for i in items if i["status"] == "pending")
        facts.update(taken=taken, total=len(items), pending=pending,
                     missed=[{"brand": i["brand"], "reason": i["reason"]} for i in missed])
        if taken + len(missed) == 0:
            lines.append(f"Aaj abhi tak {who} se dawai ki baat nahi hui hai." if hi else f"No answers from {who} yet today.")
        else:
            lines.append(f"Aaj {who} ne {len(items)} mein se {taken} dawaiyan li hain." if hi
                         else f"Today {who} has taken {taken} of {len(items)} doses.")
        for i in missed[:2]:
            r = REASON[lang].get(i["reason"] or "", "")
            if hi:
                lines.append(f"{i['brand']} nahi li" + (f", wajah: {r}." if r else "."))
            else:
                lines.append(f"{i['brand']} was missed" + (f" because of {r}." if r else "."))
        if pending and taken + len(missed):
            lines.append(f"{pending} dawai ke baare mein abhi poochna baaki hai." if hi else f"{pending} still to ask about.")
        days = 1
    else:
        days = 7 if period == "week" else 30
        rep = report.build(db, p.id, days=days)
        facts.update(pct=rep["overall_pct"], red_flags=len(rep["red_flags"]))
        span = ("is hafte" if days == 7 else "is mahine") if hi else ("this week" if days == 7 else "this month")
        lines.append(f"{span.capitalize()} {who} ne {rep['overall_pct']} pratishat dawaiyan li." if hi
                     else f"{span.capitalize()}, {who} took {rep['overall_pct']}% of doses.")
        worst = max(rep["adherence"], key=lambda a: a["missed"], default=None)
        reason = max(rep["missed_reasons"].items(), key=lambda kv: kv[1], default=(None, 0))[0]
        if worst and worst["missed"]:
            r = REASON[lang].get(reason or "", "")
            facts["missed"] = [{"brand": worst["brand"], "count": worst["missed"], "reason": reason}]
            if hi:
                lines.append(f"{worst['brand']} {_times_word(worst['missed'], 'hi')} chhooti" + (f", zyaadatar wajah: {r}." if r else "."))
            else:
                lines.append(f"{worst['brand']} was missed {_times_word(worst['missed'], 'en')}" + (f", mostly because of {r}." if r else "."))
        if rep["red_flags"]:
            n = len(rep["red_flags"])
            lines.append(f"{n} zaroori alert aaye the." if hi else f"There {'was' if n == 1 else 'were'} {n} urgent alert{'s' if n > 1 else ''}.")

    # symptoms mentioned in the period
    since = datetime.combine(clock.now().date() - timedelta(days=days - 1), time.min)
    counts: dict[str, int] = {}
    for s in db.query(Symptom).filter(Symptom.patient_id == p.id, Symptom.created_at >= since):
        if s.name not in NOT_SYMPTOMS:
            counts[s.name] = counts.get(s.name, 0) + 1
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:2]
    facts["symptoms"] = [{"name": n, "count": c} for n, c in top]
    if top:
        said = _join([f"{_sym(n, lang)} ({_times_word(c, lang)})" if hi else f"{_sym(n, lang)} {_times_word(c, lang)}"
                      for n, c in top], lang)
        lines.append(f"{who} ne {said} ki baat ki." if hi else f"{who} mentioned {said}.")

    open_alerts = db.query(Alert).filter_by(patient_id=p.id, acknowledged_at=None).count()
    facts["alerts_open"] = open_alerts
    if open_alerts:
        lines.append(f"Dashboard par {open_alerts} alert aapka intezaar kar rahe hain." if hi
                     else f"{open_alerts} alert{'s are' if open_alerts > 1 else ' is'} waiting for you on the dashboard.")

    low = [stock.forecast(m) for m in p.medicines if m.active]
    low = [f for f in low if f["low"]]
    facts["low_stock"] = [{"brand": f["brand"], "days_left": f["days_left"]} for f in low]
    for f in low[:2]:
        d = int(f["days_left"])
        lines.append(f"{f['brand']} {d} din mein khatam ho jayegi." if hi else f"{f['brand']} runs out in {d} day{'s' if d != 1 else ''}.")

    nc = scheduler.next_call(db, p)
    if nc:
        facts["next_call"] = {"slot": nc["slot"], "at": nc["at"].isoformat()}
        lines.append(f"Agla call {_when(nc['at'], lang)}." if hi else f"Next call {_when(nc['at'], lang)}.")

    lines.append("Sehat se judi koi bhi baat doctor se zaroor poochiye." if hi else "For anything medical, please check with the doctor.")
    return {"text": " ".join(lines), "lines": lines, "facts": facts}
