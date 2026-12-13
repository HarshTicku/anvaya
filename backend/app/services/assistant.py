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

from app import clock, locales
from app.models import Alert, Medicine, Patient, Symptom
from app.providers import ProviderError, llm
from app.schemas import CareAction, CareParse, PatientPatch
from app.services import care_rules, report, scheduler, stock
from app.services.today import today_status

log = logging.getLogger("anvaya.assistant")
UNDERSTOOD = 0.6
LANGS = tuple(locales.table("assistant"))  # English plus any language whose file has an assistant block
LIMIT_RANGE = {"sugar_min": (40, 200), "sugar_max": (120, 600), "bp_sys_min": (60, 140), "bp_sys_max": (100, 260)}


def _text(lang: str) -> dict:
    return locales.ALL[lang if lang in LANGS else locales.BASE]["assistant"]


NOT_SYMPTOMS = {"concern", "note", "wellbeing_note", "side_effect"}


# ───────────────────────── understanding ─────────────────────────

def _spoken() -> str:
    names = [_text(lang)["speech_names"] for lang in sorted(LANGS, key=lambda x: x != locales.BASE)]
    return ", ".join(names[:-1]) + (", " if len(names) > 1 else "") + names[-1]


def _prompt(p: Patient, meds: list[Medicine], text: str) -> str:
    rows = "\n".join(f"- id {m.id}: {m.brand} ({m.generic}) {m.dose}, taken {'+'.join(m.times or [])}, stock {m.stock}, "
                     f"also called {', '.join(m.aliases or []) or '-'}" for m in meds)
    return f"""A family member is talking to the dashboard of Anvaya, a medicine-reminder service for their elderly relative.
They may speak {_spoken()}; speech-to-text may misspell words.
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
    text = _text(lang)
    return text["times_join"].join(text["slot"][t] for t in ts or []).capitalize() or "—"


def _ref(p: Patient, lang: str) -> str:
    """How Anvaya refers to the patient when speaking to family in this language."""
    return _text(lang)["patient_ref"].format(first=p.name.split()[0], honorific=p.honorific)


def _say(p: Patient, a: CareAction, m, lang: str) -> str:
    text = _text(lang)
    template = text["say"].get(a.kind)
    if not template:
        return a.kind
    return template.format(
        brand=m.brand if m else "", ref=_ref(p, lang), name=a.name, dose=a.dose,
        n=int(a.value) if a.value is not None else "",
        value=f"{a.value:g}" if a.value is not None else "",
        slot=a.slot, slot_name=text["slot"].get(a.slot or "", ""),
        time=_t12(a.time) if a.time else "",
        times=_times(a.times, lang).lower() if a.times else (_times(m.times, lang).lower() if m else ""),
        limit=text["limit"].get(a.limit or "", ""))


def describe(p: Patient, a: CareAction, lang: str) -> dict:
    """A card for the UI (English) plus the short phrase Anvaya speaks (in lang)."""
    m = next((x for x in p.medicines if x.id == a.medicine_id), None)
    first = p.name.split()[0]
    say = _say(p, a, m, lang)
    if a.kind == "set_stock":
        return {"title": f"{m.brand} stock", "before": f"{m.stock} tablets", "after": f"{int(a.value)} tablets", "say": say}
    if a.kind == "add_stock":
        return {"title": f"{m.brand} refill", "before": f"{m.stock} tablets", "after": f"{m.stock + int(a.value)} tablets", "say": say}
    if a.kind == "set_call_time":
        old = (p.call_times or {}).get(a.slot)
        return {"title": f"{a.slot.capitalize()} call", "before": _t12(old) if old else "—", "after": _t12(a.time), "say": say}
    if a.kind == "set_med_times":
        return {"title": f"When {m.brand} is taken", "before": _times(m.times), "after": _times(a.times), "say": say}
    if a.kind == "set_dose":
        return {"title": f"{m.brand} dose", "before": m.dose or "—", "after": a.dose,
                "warn": "Change a dose only if the doctor said so.", "say": say}
    if a.kind == "add_medicine":
        after = " · ".join(x for x in [a.dose, _times(a.times)] if x)
        return {"title": "New medicine", "before": "—", "after": f"{a.name} · {after}" if after else a.name,
                "warn": "Add how it looks in the editor, so Anvaya can describe it to them.", "say": say}
    if a.kind == "remove_medicine":
        return {"title": f"Stop {m.brand}", "before": _times(m.times), "after": "Stopped",
                "warn": "Only if the doctor said so. Anvaya will stop asking about it.", "say": say}
    if a.kind == "restore_medicine":
        return {"title": f"Bring back {m.brand}", "before": "Stopped", "after": _times(m.times), "say": say}
    if a.kind == "set_limit":
        old = (p.limits or {}).get(a.limit)
        return {"title": _text(locales.BASE)["limit"][a.limit].capitalize(), "before": f"{old:g}" if old is not None else "—",
                "after": f"{a.value:g}", "say": say}
    if a.kind == "ring_now":  # an action, not a change: no "before"
        where = f"{first}'s phone" if p.call_channel == "phone" else f"{first}'s browser phone"
        return {"title": f"Call {first} now", "before": "", "after": f"Rings {where}", "say": say}
    return {"title": a.kind, "before": "", "after": "", "say": say}


def _join(parts: list[str], lang: str) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + _text(lang)["join"] + parts[-1]


def _proposal(p: Patient, cards: list[dict], lang: str) -> str:
    """The question before anything happens. A call is an action, so it isn't described as a change."""
    ring = any(c["action"]["kind"] == "ring_now" for c in cards)
    items = _join([c["say"] for c in cards if c["action"]["kind"] != "ring_now"], lang)
    key = "call" if not items else "change_and_call" if ring else "change"
    return _text(lang)["propose"][key].format(items=items, ref=_ref(p, lang))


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
    return {"intent": "unclear", "reply": _text(lang)["unclear"], "proposals": []}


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
    words = _text(lang)["applied"]
    parts = [words["done"].format(items=_join(changed, lang))] if changed else []
    if rang:
        parts.append(words["calling"].format(ref=_ref(p, lang)))
    reply = (" ".join(parts) or words["nothing"]) + (words["failed"] if failed else "")
    return {"reply": reply, "done": done, "failed": failed, "undo": [u.model_dump(exclude_none=True) for u in undo]}


# ───────────────────────── summary ─────────────────────────

def _sym(name: str, lang: str) -> str:
    return _text(lang)["symptoms"].get(name, name.replace("_", " "))


def _times_word(n: int, lang: str) -> str:
    count = _text(lang)["count"]
    return count["once" if n == 1 else "twice" if n == 2 else "many"].format(n=n)


def _when(at, lang: str) -> str:
    when = _text(lang)["when"]
    day = when["today" if at.date() == clock.now().date() else "tomorrow"]
    return when["format"].format(day=day, time=_t12(at.strftime("%H:%M")))


def summary(db, p: Patient, period: str, lang: str) -> dict:
    """A short, spoken-style summary built only from recorded data, with fixed sentences."""
    lang = lang if lang in LANGS else "en"
    text = _text(lang)
    say, reasons = text["summary"], text["reason"]
    who = _ref(p, lang)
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
            lines.append(say["no_answers"].format(who=who))
        else:
            lines.append(say["taken"].format(who=who, taken=taken, total=len(items)))
        for i in missed[:2]:
            r = reasons.get(i["reason"] or "", "")
            lines.append(say["missed_why" if r else "missed"].format(brand=i["brand"], reason=r))
        if pending and taken + len(missed):
            lines.append(say["pending"].format(pending=pending))
        days = 1
    else:
        days = 7 if period == "week" else 30
        rep = report.build(db, p.id, days=days)
        facts.update(pct=rep["overall_pct"], red_flags=len(rep["red_flags"]))
        span = say["week" if days == 7 else "month"]
        lines.append(say["percent"].format(span=span.capitalize(), who=who, pct=rep["overall_pct"]))
        worst = max(rep["adherence"], key=lambda a: a["missed"], default=None)
        reason = max(rep["missed_reasons"].items(), key=lambda kv: kv[1], default=(None, 0))[0]
        if worst and worst["missed"]:
            r = reasons.get(reason or "", "")
            facts["missed"] = [{"brand": worst["brand"], "count": worst["missed"], "reason": reason}]
            lines.append(say["worst_why" if r else "worst"].format(
                brand=worst["brand"], times=_times_word(worst["missed"], lang), reason=r))
        if rep["red_flags"]:
            n = len(rep["red_flags"])
            lines.append(say["urgent_one" if n == 1 else "urgent_many"].format(n=n))

    # symptoms mentioned in the period
    since = datetime.combine(clock.now().date() - timedelta(days=days - 1), time.min)
    counts: dict[str, int] = {}
    for s in db.query(Symptom).filter(Symptom.patient_id == p.id, Symptom.created_at >= since):
        if s.name not in NOT_SYMPTOMS:
            counts[s.name] = counts.get(s.name, 0) + 1
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:2]
    facts["symptoms"] = [{"name": n, "count": c} for n, c in top]
    if top:
        said = _join([say["symptom"].format(symptom=_sym(n, lang), count=_times_word(c, lang)) for n, c in top], lang)
        lines.append(say["mentioned"].format(who=who, items=said))

    open_alerts = db.query(Alert).filter_by(patient_id=p.id, acknowledged_at=None).count()
    facts["alerts_open"] = open_alerts
    if open_alerts:
        lines.append(say["alerts_one" if open_alerts == 1 else "alerts_many"].format(n=open_alerts))

    low = [stock.forecast(m) for m in p.medicines if m.active]
    low = [f for f in low if f["low"]]
    facts["low_stock"] = [{"brand": f["brand"], "days_left": f["days_left"]} for f in low]
    for f in low[:2]:
        d = int(f["days_left"])
        lines.append(say["low_one" if d == 1 else "low_many"].format(brand=f["brand"], days=d))

    nc = scheduler.next_call(db, p)
    if nc:
        facts["next_call"] = {"slot": nc["slot"], "at": nc["at"].isoformat()}
        lines.append(say["next_call"].format(when=_when(nc["at"], lang)))

    lines.append(say["medical"])
    return {"text": " ".join(lines), "lines": lines, "facts": facts}
