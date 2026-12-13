"""Proactive daily calls. No cron: evaluated whenever the phone or dashboard polls (every few seconds)."""
from datetime import datetime, time, timedelta

import logging
import threading

from app import clock
from app.config import settings
from app.models import Alert, Call, Patient
from app.services import retries, telephony

log = logging.getLogger("anvaya.scheduler")

RING_TIMEOUT = timedelta(minutes=2)   # unanswered ring -> missed -> retry +15/+30
DUE_WINDOW = timedelta(hours=2)       # don't start a morning call in the evening
STALE_LIVE = timedelta(minutes=15)    # an "in_progress" call older than this was abandoned (tab closed, crash)
DAILY_DIAL_CAP = settings.daily_dial_cap  # dialled phone calls per patient per day; a runaway loop or abuse stops here
RETRY_GRACE = timedelta(hours=1)      # a retry not rung within this of its time (or from an earlier day) expires


def _slot_time(day, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(day, time(h, m))

# A live browser call says or hears something at least every ~60 s (silence prompts, the longest answer).
IDLE_BROWSER_CALL = timedelta(seconds=75)


def end_abandoned_browser_calls(db, p: Patient) -> None:
    """End browser calls that have gone quiet (tab closed, crash). Phone calls are Twilio's to end."""
    now = clock.now()
    for c in db.query(Call).filter(Call.patient_id == p.id, Call.status == "in_progress", Call.twilio_sid.is_(None)).all():
        lines = c.transcript or []
        last = datetime.fromisoformat(lines[-1]["ts"]) if lines else (c.started_at or c.scheduled_at)
        if last and now - last > IDLE_BROWSER_CALL:
            c.status, c.outcome, c.ended_at = "completed", c.outcome or "hung_up", now
    db.commit()


def has_live_call(db, p: Patient) -> bool:
    """A call is on right now: in progress (and not abandoned: older than STALE_LIVE), or ringing on the phone
    (has a Twilio sid)."""
    now = clock.now()
    for c in db.query(Call).filter(
            Call.patient_id == p.id,
            (Call.status == "in_progress") | ((Call.status == "ringing") & Call.twilio_sid.isnot(None))).all():
        if c.status == "in_progress":
            began = c.started_at or c.scheduled_at
            if began and now - began > STALE_LIVE:
                continue
        return True
    return False


def _rearmed(c: Call) -> bool:
    return bool((c.state or {}).get("rearmed"))


def rearm_slot(db, p: Patient, slot: str) -> None:
    """The slot's time was changed to a moment still ahead today: today's earlier finished call for it no longer
    counts, so ensure_due_calls rings again at the new time. (Flag in Call.state; slot stays untouched.)"""
    start_of_day = datetime.combine(clock.now().date(), time.min)
    for c in db.query(Call).filter(Call.patient_id == p.id, Call.direction == "outbound", Call.slot == slot,
                                   Call.scheduled_at >= start_of_day,
                                   Call.status.in_(("completed", "missed", "scheduled"))).all():
        if c.status == "scheduled":
            if c.scheduled_at < start_of_day + timedelta(days=1):
                db.delete(c)  # a pending retry for the old time must not fire as well
            continue
        if not _rearmed(c):
            c.state = {**(c.state or {}), "rearmed": True}


def _stale_retry(c: Call, now: datetime) -> bool:
    """Nobody rang it in time (server asleep, browser closed): ringing it hours later, or the next day at midnight,
    helps no one."""
    return c.scheduled_at < now - RETRY_GRACE or c.scheduled_at.date() < now.date()


def expire_stale_retries(db, p: Patient) -> int:
    """Close overdue retries/rechecks as 'expired' (not a miss: the patient was never rung). Caller commits."""
    now = clock.now()
    n = 0
    for c in db.query(Call).filter(Call.patient_id == p.id, Call.status == "scheduled", Call.scheduled_at <= now):
        if _stale_retry(c, now):
            c.status, c.outcome, c.ended_at = "completed", "expired", now
            n += 1
    if n:
        log.info("patient %s: %d stale retr%s expired, not rung", p.id, n, "y" if n == 1 else "ies")
    return n


def promote_due_retries(db, p: Patient) -> Call | None:
    """A scheduled retry/recheck whose time has come starts ringing (unless a call is already live).
    Retries more than RETRY_GRACE overdue, or from an earlier day, expire instead."""
    if has_live_call(db, p):
        return None
    expired = expire_stale_retries(db, p)
    c = (db.query(Call).filter(Call.patient_id == p.id, Call.status == "scheduled", Call.scheduled_at <= clock.now())
         .order_by(Call.scheduled_at).first())
    if c:
        c.status, c.scheduled_at = "ringing", clock.now()  # ring timeout counts from now
    if c or expired:
        db.commit()
    return c


_place_lock = threading.Lock()
_warned_not_ready = False


def place_phone_call(db, p: Patient, c: Call) -> bool:
    """Dial a ringing call of a phone-channel patient. Returns True if dialled (or already dialled).
    No usable number -> missed/no_phone + high alert. Twilio not configured -> stays ringing (logged once)."""
    global _warned_not_ready
    with _place_lock:
        db.refresh(c)
        if c.twilio_sid or c.status != "ringing":
            return bool(c.twilio_sid)
        if has_live_call(db, p):  # another call is on (or a concurrent poll already dialled this slot)
            c.status, c.outcome, c.ended_at = "completed", "superseded", clock.now()
            db.commit()
            return False
        if not settings.twilio_ready():
            if not _warned_not_ready:
                log.warning("Twilio is not configured: phone calls are left ringing, nothing is dialled")
                _warned_not_ready = True
            return False
        day = clock.now().replace(hour=0, minute=0, second=0, microsecond=0)
        dialled = db.query(Call).filter(Call.patient_id == p.id, Call.twilio_sid.isnot(None),
                                        Call.scheduled_at >= day).count()
        if dialled >= DAILY_DIAL_CAP:
            log.warning("daily dial cap (%s) reached for patient %s: call %s not dialled", DAILY_DIAL_CAP, p.id, c.id)
            retry = retries.register_miss(db, c, outcome="dial_cap")
            if retry is not None:
                db.delete(retry)
                db.commit()
            return False
        to = telephony.e164(p.phone)
        if to is None:
            db.add(Alert(patient_id=p.id, call_id=c.id, priority="high", type="no_phone",
                         message=f"Phone number missing for {p.name}", created_at=clock.now()))
            retry = retries.register_miss(db, c, outcome="no_phone")
            if retry is not None:  # the retries would hit no_phone again (3 alerts): cancel it
                db.delete(retry)
                db.commit()
            return False
        try:
            sid = telephony.place_call(c, to)
        except Exception:
            log.exception("placing call %s to patient %s failed", c.id, p.id)
            retries.register_miss(db, c, outcome="dial_failed")
            return False
        c.twilio_sid, c.channel = sid, "phone"
        db.commit()
        return True


def ensure_due_calls(db, p: Patient) -> Call | None:
    """Time out unanswered rings, start today's slot call when due. Returns the ringing call, if any."""
    now = clock.now()
    seen_slots = set()
    for c in db.query(Call).filter_by(patient_id=p.id, status="ringing").order_by(Call.id).all():
        if c.twilio_sid:
            continue  # phone calls: Twilio's status callback decides
        if c.direction == "outbound" and c.slot is not None and c.slot in seen_slots:
            c.status, c.outcome, c.ended_at = "completed", "superseded", now  # concurrent duplicate: keep the oldest
            continue
        seen_slots.add(c.slot)
        if c.scheduled_at and now - c.scheduled_at > RING_TIMEOUT:
            retries.register_miss(db, c)
    if has_live_call(db, p):
        db.commit()
        return db.query(Call).filter_by(patient_id=p.id, status="ringing").order_by(Call.id.desc()).first()
    start_of_day = datetime.combine(now.date(), time.min)
    for slot, hhmm in (p.call_times or {}).items():
        t = _slot_time(now.date(), hhmm)
        if not (t <= now < t + DUE_WINDOW):
            continue
        today = db.query(Call).filter(Call.patient_id == p.id, Call.direction == "outbound", Call.slot == slot,
                                      Call.scheduled_at >= start_of_day).all()
        if not any(not _rearmed(c) for c in today):
            db.add(Call(patient_id=p.id, direction="outbound", slot=slot, status="ringing", attempt=1,
                        scheduled_at=now, state={}, transcript=[]))
    db.commit()
    return db.query(Call).filter_by(patient_id=p.id, status="ringing").order_by(Call.id.desc()).first()


def next_call(db, p: Patient) -> dict | None:
    now = clock.now()
    options = []
    retry = next((c for c in db.query(Call).filter(Call.patient_id == p.id, Call.status == "scheduled")
                  .order_by(Call.scheduled_at) if not _stale_retry(c, now)), None)  # stale ones will expire
    if retry:
        options.append({"slot": retry.slot, "at": retry.scheduled_at, "kind": "retry", "attempt": retry.attempt})
    for day in (now.date(), now.date() + timedelta(days=1)):
        for slot, hhmm in (p.call_times or {}).items():
            t = _slot_time(day, hhmm)
            if t > now:
                options.append({"slot": slot, "at": t, "kind": "scheduled", "attempt": 1})
    return min(options, key=lambda o: o["at"]) if options else None
