"""Alerts reach the family: WhatsApp for alerts, an urgent voice call for red ones.

Delivery hangs off the database session itself, so an alert created anywhere (call engine, retries,
scheduler) is delivered once its transaction commits, with no change at those call sites:
  after_flush    remember ids of new Alert rows in session.info
  after_commit   hand them to a single background worker (skipped when Twilio is not configured)
  after_rollback forget them
The worker re-reads each alert in its own Session on the same engine, so an alert that was undone
(amend) or already notified is skipped. Errors are logged, never raised.
"""
import hashlib
import logging
import os
import queue
import secrets
import threading
import time
from datetime import timedelta
from html import escape

from sqlalchemy import event
from sqlalchemy.orm import Session

from app import clock
from app.config import settings
from app.engine import templates as T
from app.models import Alert, Patient
from app.providers import speech
from app.services import telephony

log = logging.getLogger("anvaya.notify")

INLINE = False  # tests: run delivery in the committing thread instead of the worker
CALL_GAP = timedelta(minutes=10)
MAX_AGE = timedelta(minutes=10)  # older alerts (seed data, backlog after downtime) are never pushed to the family
NOTIFY_DELAY_S = 3.0  # worker waits first, so an alert undone by an amend within this window is never sent
_INFO = "anvaya_new_alerts"
_q: "queue.Queue[tuple[int, object]]" = queue.Queue()
_worker: threading.Thread | None = None
_lock = threading.Lock()


# ---- delivery -------------------------------------------------------------------------------

def _wants_whatsapp(alert: Alert, cg) -> bool:
    prefs = cg.alert_prefs or {}
    if alert.priority in ("red", "high"):
        return bool(prefs.get("priority", True))
    if alert.priority == "normal":
        return bool(prefs.get("daily_summary", True))
    return False


def _body(alert: Alert, patient_name: str) -> str:
    tag = {"red": "[URGENT] ", "high": "[Important] "}.get(alert.priority, "")
    return f"{tag}{patient_name}: {alert.message} — Anvaya"


def _symptom_key(alert: Alert) -> str:
    from app.engine.call_engine import RED_FLAG_EN
    msg = alert.message or ""
    if msg.startswith("RED FLAG: "):
        head = msg[len("RED FLAG: "):].split(".", 1)[0].strip()
        for k, v in RED_FLAG_EN.items():
            if v == head:
                return k
    return "_"


def _tts_url(text: str, lang: str, private: bool = False) -> str | None:
    """Synthesize (cached) and return the public URL of the WAV, or None."""
    base = (settings.public_api_url or "").rstrip("/")
    if not base:
        return None
    b64, provider = speech.tts(text, lang)
    if not b64 or not provider:
        return None
    key = speech.cache_key(provider, lang, text)
    if private:
        # unguessable copy: the public URL must not reveal the symptom to anyone who can guess the text
        key = hashlib.sha1(f"{key}{secrets.token_hex(16)}".encode()).hexdigest()
    path = os.path.join(settings.audio_dir, "tts", f"{key}.wav")
    if not os.path.exists(path):
        import base64
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(base64.b64decode(b64))
        except OSError:
            return None
    return f"{base}/tts/{key}.wav"


def urgent_twiml(patient, alert: Alert) -> str:
    lang = patient.language if patient.language in T.LINES else "en"
    word = T.SYMPTOM_WORD[lang].get(_symptom_key(alert), T.SYMPTOM_WORD[lang]["_"])
    text, text_en = T.line(lang, "caregiver_urgent", honorific=patient.honorific, symptom_word=word)
    url = None
    try:
        url = _tts_url(text, lang, private=True)
    except Exception as e:  # noqa: BLE001
        log.warning("urgent TTS failed: %s", e)
    if url:
        play = f"<Play>{escape(url)}</Play>"
    else:
        en_word = T.SYMPTOM_WORD["en"].get(_symptom_key(alert), T.SYMPTOM_WORD["en"]["_"])
        en = T.line("en", "caregiver_urgent", honorific=patient.honorific, symptom_word=en_word)[0]
        play = f'<Say language="en-IN">{escape(en)}</Say>'
    return f'<Response>{play}<Pause length="1"/>{play}</Response>'


def _called_recently(db, alert: Alert) -> bool:
    since = clock.now() - CALL_GAP
    others = db.query(Alert).filter(Alert.patient_id == alert.patient_id, Alert.id != alert.id,
                                    Alert.notified_at.isnot(None), Alert.notified_at >= since).all()
    return any(e.get("channel") == "call" and e.get("status") == "sent" for o in others for e in (o.notify_log or []))


def deliver(db, alert: Alert) -> None:
    if alert.notified_at or not (settings.twilio_ready() or settings.whatsapp_ready()):
        return
    if alert.created_at and alert.created_at < clock.now() - MAX_AGE:
        return
    patient = db.get(Patient, alert.patient_id)
    if patient is None:
        return
    # Claim the alert in the database before sending: two processes (two workers, an overlapping deploy, the
    # start-up re-queue) handling the same alert must not both call and message the family.
    claimed_at = clock.now()
    if not _set_notified(db, alert.id, claimed_at, only_if_unset=True):
        return
    log_entries: list[dict] = []
    call_ok = alert.priority == "red" and settings.twilio_ready() and not _called_recently(db, alert)
    twiml = None
    for cg in patient.caregivers:
        to = telephony.e164(cg.phone)
        if not to:
            continue
        if settings.whatsapp_ready() and _wants_whatsapp(alert, cg):
            e = {"channel": "whatsapp", "to": to, "name": cg.name}
            try:
                e.update(status="sent", sid=telephony.send_whatsapp(to, _body(alert, patient.name)))
            except Exception as ex:  # noqa: BLE001
                log.warning("whatsapp to %s failed: %s", cg.name, ex)  # name, not number, in logs
                e.update(status="failed", error=str(ex)[:200])
            log_entries.append(e)
        if call_ok and (cg.alert_prefs or {}).get("priority", True):
            e = {"channel": "call", "to": to, "name": cg.name}
            try:
                twiml = twiml or urgent_twiml(patient, alert)
                e.update(status="sent", sid=telephony.play_call(to, twiml))
            except Exception as ex:  # noqa: BLE001
                log.warning("urgent call to %s failed: %s", cg.name, ex)
                e.update(status="failed", error=str(ex)[:200])
            log_entries.append(e)
    if log_entries:
        alert.notify_log = list(alert.notify_log or []) + log_entries
        alert.notified_at = claimed_at
        db.commit()
    else:  # nothing was sent (no reachable caregiver, prefs off): release the claim
        _set_notified(db, alert.id, None)


def _set_notified(db, alert_id: int, value, only_if_unset: bool = False) -> bool:
    """Write notified_at straight to the database (committed). With only_if_unset, a conditional update that
    succeeds for exactly one caller: the claim."""
    q = db.query(Alert).filter(Alert.id == alert_id)
    if only_if_unset:
        q = q.filter(Alert.notified_at.is_(None))
    n = q.update({Alert.notified_at: value}, synchronize_session=False)
    db.commit()
    return n == 1


# ---- session hook ---------------------------------------------------------------------------

def _run(alert_id: int, bind, delay: float = 0.0) -> None:
    try:
        if delay:
            time.sleep(delay)
        with Session(bind=bind, expire_on_commit=False) as db:
            alert = db.get(Alert, alert_id)  # fresh read after the delay: skipped if deleted (amend)
            if alert is None or alert.notified_at:
                return
            deliver(db, alert)
    except Exception as e:  # noqa: BLE001
        log.warning("alert %s delivery failed: %s", alert_id, e)


def _loop() -> None:
    while True:
        alert_id, bind = _q.get()
        _run(alert_id, bind, NOTIFY_DELAY_S)


def alert_created(alert_id: int, bind) -> None:
    """Deliver one committed alert (background worker, or inline when INLINE)."""
    if INLINE:
        _run(alert_id, bind)
        return
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_loop, daemon=True, name="anvaya-notify")
            _worker.start()
    _q.put((alert_id, bind))


def requeue_undelivered(bind) -> int:
    """After a restart: queue recent alerts the in-memory worker never delivered (it died with the process)."""
    if not (settings.twilio_ready() or settings.whatsapp_ready()):
        return 0
    with Session(bind=bind) as db:
        ids = [a for (a,) in db.query(Alert.id).filter(Alert.notified_at.is_(None),
                                                         Alert.created_at >= clock.now() - MAX_AGE)]
    for alert_id in ids:
        alert_created(alert_id, bind)
    if ids:
        log.info("re-queued %d undelivered alert(s) after start-up", len(ids))
    return len(ids)


def _after_flush(session, _ctx) -> None:
    ids = [a.id for a in session.new if isinstance(a, Alert) and a.id is not None]
    if ids:
        session.info.setdefault(_INFO, []).extend(ids)


def _after_commit(session) -> None:
    pending = session.info.pop(_INFO, None)
    if not pending or not (settings.twilio_ready() or settings.whatsapp_ready()):
        return
    bind = session.get_bind()
    for alert_id in pending:
        alert_created(alert_id, bind)


def _after_rollback(session) -> None:
    session.info.pop(_INFO, None)


_registered = False


def register() -> None:
    global _registered
    if _registered:
        return
    _registered = True
    event.listen(Session, "after_flush", _after_flush)
    event.listen(Session, "after_commit", _after_commit)
    event.listen(Session, "after_rollback", _after_rollback)


register()
