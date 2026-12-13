"""Patterns across recent calls, for the family and the doctor.

Plain rules over recorded data, no LLM. Each insight says what was observed and when, never what it means
medically. Order: "watch" items first, then "info".
"""
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta

from app import clock
from app.models import Call, DoseEvent, Medicine, StockCheck, Symptom
from app.services import stock

WINDOW_DAYS = 14
RECENT_DAYS = 7
NOT_DIAGNOSIS = "For the doctor to review; Anvaya does not diagnose."
# symptom names that are containers, not symptoms
NOT_SYMPTOMS = {"concern", "note", "wellbeing_note", "side_effect"}
MISS = ("missed", "partial")
NO_ANSWER = ("no_answer", "no_response")


def _label(name: str) -> str:
    return name.replace("_", " ")


def _dates(ds) -> str:
    return ", ".join(f"{d.day} {d.strftime('%b')}" for d in sorted(ds))


def _pct(evs) -> float | None:
    if not evs:
        return None
    return 100 * sum(1 if e.status == "taken" else 0.5 if e.status == "partial" else 0 for e in evs) / len(evs)


def _insight(kind, level, title, detail, medicine_id=None, evidence=()) -> dict:
    return {"kind": kind, "level": level, "title": title, "detail": detail, "medicine_id": medicine_id,
            "evidence": [d.isoformat() if isinstance(d, date) else d for d in evidence]}


def build(db, patient_id: int) -> list[dict]:
    today = clock.now().date()
    start = today - timedelta(days=WINDOW_DAYS)
    recent_start = today - timedelta(days=RECENT_DAYS)  # "last 7 days" = after this date
    start_dt = datetime.combine(start, time.min)

    meds = {m.id: m for m in db.query(Medicine).filter_by(patient_id=patient_id).all()}
    events = [e for e in db.query(DoseEvent).filter(DoseEvent.patient_id == patient_id, DoseEvent.date > start,
                                                    DoseEvent.date <= today).all()
              if not (e.date == today and e.status == "pending")]   # today's dose may still be taken
    syms = db.query(Symptom).filter(Symptom.patient_id == patient_id, Symptom.created_at >= start_dt).all()
    out: list[dict] = []
    explained: set[str] = set()  # symptoms already named by a side-effect insight

    # 1. A medicine repeatedly skipped because of a side effect
    side = defaultdict(list)
    for e in events:
        if e.status in MISS and e.reason == "side_effect":
            side[e.medicine_id].append(e)
    for mid, evs in side.items():
        if len(evs) < 2 or mid not in meds:
            continue
        ds = {e.date for e in evs}
        call_ids = {e.call_id for e in evs if e.call_id}
        names = Counter(s.name for s in syms if s.kind == "side_effect" and s.name not in NOT_SYMPTOMS
                        and (s.call_id in call_ids or s.created_at.date() in ds))
        explained |= set(names)
        what = " and ".join(_label(n) for n, _ in names.most_common(2)) or "side effects"
        out.append(_insight(
            "side_effect_misses", "watch", f"{meds[mid].brand} skipped {len(evs)} times because of {what}",
            f"Missed on {_dates(ds)}, each time with {what} given as the reason. {NOT_DIAGNOSIS}",
            medicine_id=mid, evidence=sorted(ds)))

    # 2. The same symptom on several days this week
    days_by = defaultdict(set)
    for s in syms:
        d = s.created_at.date()
        if s.name not in NOT_SYMPTOMS and d > recent_start:
            days_by[s.name].add(d)
    for name, ds in sorted(days_by.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if len(ds) >= 3 and name not in explained:
            out.append(_insight("recurring_symptom", "watch",
                                f"{_label(name).capitalize()} on {len(ds)} of the last {RECENT_DAYS} days",
                                f"Reported on {_dates(ds)}. {NOT_DIAGNOSIS}", evidence=sorted(ds)))

    # 3. Pill count that doesn't match the doses reported (latest count per medicine)
    latest: dict[int, StockCheck] = {}
    for c in db.query(StockCheck).filter(StockCheck.patient_id == patient_id, StockCheck.created_at >= start_dt) \
               .order_by(StockCheck.created_at).all():
        latest[c.medicine_id] = c
    for c in latest.values():
        kind = stock.count_mismatch(c.expected, c.reported)
        if kind and c.medicine_id in meds:
            brand = meds[c.medicine_id].brand
            out.append(_insight("pill_count", "watch", f"{brand} pill count doesn't match the doses reported",
                                stock.mismatch_message(brand, c.expected, c.reported, kind),
                                medicine_id=c.medicine_id, evidence=[c.created_at.date()]))

    # 4. Adherence falling: last 7 days against the 7 before
    recent = [e for e in events if e.date > recent_start]
    prior = [e for e in events if e.date <= recent_start]
    r_pct, p_pct = _pct(recent), _pct(prior)
    if r_pct is not None and p_pct is not None and len(recent) >= 4 and len(prior) >= 4 \
            and p_pct - r_pct >= 15 and r_pct < 85:
        out.append(_insight("adherence_drop", "watch",
                            f"Doses taken fell from {round(p_pct)}% to {round(r_pct)}% this week",
                            f"{round(p_pct)}% of scheduled doses were taken in the week before, {round(r_pct)}% in "
                            f"the last {RECENT_DAYS} days."))

    # 5. Calls going unanswered
    unanswered = db.query(Call).filter(Call.patient_id == patient_id, Call.direction == "outbound",
                                       Call.outcome.in_(NO_ANSWER),
                                       Call.scheduled_at >= datetime.combine(recent_start, time.min)).all()
    if len(unanswered) >= 2:
        ds = {c.scheduled_at.date() for c in unanswered}
        out.append(_insight("unanswered_calls", "watch", f"{len(unanswered)} calls went unanswered this week",
                            f"No answer on {_dates(ds)}. Worth checking the phone is charged and nearby.",
                            evidence=sorted(ds)))

    # 6. One time of day missed far more often than the other (by rate: morning may simply hold more pills)
    sched = Counter(e.slot for e in events)
    missed = Counter(e.slot for e in events if e.status in MISS)
    if len(sched) >= 2:
        rate = {s: missed[s] / n for s, n in sched.items()}
        worst = max(rate, key=lambda s: (rate[s], s))
        best = min(rate, key=lambda s: (rate[s], s))
        if missed[worst] >= 3 and rate[worst] >= 2 * rate[best]:
            out.append(_insight(
                "slot_pattern", "info", f"{worst.capitalize()} doses are missed most often",
                f"{missed[worst]} of {sched[worst]} {worst} doses missed in the last {WINDOW_DAYS} days, against "
                f"{missed[best]} of {sched[best]} {best} doses. A different call time, or a family reminder at "
                f"that time, may help."))

    # 7. Answers Anvaya could not understand
    unclear = [e for e in recent if e.status == "unclear"]
    if len(unclear) >= 3:
        out.append(_insight("unclear_answers", "info",
                            f"Anvaya couldn't understand {len(unclear)} answers this week",
                            "Those doses are marked unclear, never guessed. A hearing difficulty, a noisy room or a "
                            "weak phone line can cause this; the family may want to check.",
                            evidence=sorted({e.date for e in unclear})))

    out.sort(key=lambda i: 0 if i["level"] == "watch" else 1)
    return out
