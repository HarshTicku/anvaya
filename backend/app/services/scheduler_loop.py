"""Server-side scheduler: places due calls (real phone) without any browser open.

One asyncio task ticks every 15 s; each tick runs in a worker thread with its own DB session. On Postgres a
session-level advisory lock on a dedicated connection makes sure only one API instance runs the loop.
"""
import asyncio
import logging
from datetime import timedelta

from app import clock
from app.config import settings
from app.models import Call, Patient
from app.services import retries, scheduler

log = logging.getLogger("anvaya.scheduler_loop")

INTERVAL_S = 15
LOCK_KEY = 7231
STALE_RINGING = timedelta(minutes=5)   # a phone call still "ringing" this long after it was placed: the server lost it
STALE_LIVE = scheduler.STALE_LIVE      # an "in_progress" call older than this lost its stream / its tab

_task: asyncio.Task | None = None
_lock_conn = None


def close_stale_phone_calls(db, p: Patient) -> None:
    """After a restart a phone call may still be marked ringing/in_progress; an abandoned browser call (tab closed
    without /end) stays in_progress forever. Close them; never re-dial."""
    now = clock.now()
    for c in db.query(Call).filter(Call.patient_id == p.id, Call.status.in_(("ringing", "in_progress"))).all():
        if c.status == "ringing":
            if c.twilio_sid and c.scheduled_at and now - c.scheduled_at > STALE_RINGING:
                retries.register_miss(db, c)
        else:
            began = c.started_at or c.scheduled_at
            if began and now - began > STALE_LIVE:
                c.status, c.outcome, c.ended_at = "completed", "dropped", now
                db.commit()


def tick(db) -> None:
    # Only phone patients: browser behaviour stays page-driven (no ringing calls with no tab open).
    for p in db.query(Patient).filter(Patient.call_channel == "phone").all():
        try:
            close_stale_phone_calls(db, p)
            ringing = scheduler.ensure_due_calls(db, p) or scheduler.promote_due_retries(db, p)
            if ringing and not ringing.twilio_sid:
                scheduler.place_phone_call(db, p, ringing)
        except Exception:
            db.rollback()
            log.exception("tick failed for patient %s", p.id)


def _run_tick() -> None:
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        tick(db)
    finally:
        db.close()


def _is_postgres() -> bool:
    return settings.database_url.startswith(("postgres", "postgresql"))


def _hold_lock() -> bool:
    """Postgres: try to own the advisory lock (kept on a dedicated connection). Other databases: always run."""
    global _lock_conn
    if not _is_postgres():
        return True
    from sqlalchemy import text
    from app.db import engine
    # NOTE: a session-level advisory lock only works with a session-mode / direct Postgres URL, NOT a
    # transaction pooler (pgbouncer/Supavisor transaction mode): there the lock would be tied to a random backend.
    try:
        if _lock_conn is not None:
            _lock_conn.execute(text("SELECT 1"))  # still alive -> we still hold the lock
            return True
    except Exception:
        _release_lock(broken=True)
    conn = None
    try:
        # AUTOCOMMIT: no transaction is left open (idle-in-transaction) on the long-lived lock connection.
        conn = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        if conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_KEY}).scalar():
            _lock_conn = conn
            return True
        conn.close()
    except Exception:
        log.exception("advisory lock attempt failed")
        if conn is not None:
            try:
                conn.invalidate()
                conn.close()
            except Exception:
                pass
    return False


def _release_lock(broken: bool = False) -> None:
    global _lock_conn
    from sqlalchemy import text
    conn, _lock_conn = _lock_conn, None
    if conn is None:
        return
    try:
        if broken:
            conn.invalidate()  # the connection is dead: drop it (the server frees the lock with the session)
        else:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_KEY})
    except Exception:
        try:
            conn.invalidate()
        except Exception:
            pass
    try:
        conn.close()
    except Exception:
        pass


async def _loop() -> None:
    while True:
        try:
            if await asyncio.to_thread(_hold_lock):
                await asyncio.to_thread(_run_tick)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("scheduler tick failed")
        await asyncio.sleep(INTERVAL_S)


def start(app) -> None:
    global _task
    if _task is not None and not _task.done():
        return
    if not settings.twilio_ready():  # keyless default: identical to before, nothing to dial
        log.info("scheduler loop not started (Twilio not configured)")
        return
    if settings.database_url == "sqlite://":  # in-memory DB (tests): nothing durable to schedule
        log.info("scheduler loop not started (in-memory database)")
        return
    _task = asyncio.get_running_loop().create_task(_loop())


def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        _task = None
    _release_lock()
