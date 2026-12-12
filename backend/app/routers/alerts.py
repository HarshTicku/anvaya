from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import clock
from app.db import get_db
from app.models import Alert, Caregiver, Patient

router = APIRouter()
PRIO = {"red": 0, "high": 1, "normal": 2}


def _digits(s: str | None) -> str:
    return "".join(ch for ch in (s or "") if ch.isdigit())


def caregiver_names(db: Session) -> dict:
    """last 10 digits of a caregiver's phone -> name, so delivery logs never show a number."""
    return {_digits(c.phone)[-10:]: c.name for c in db.query(Caregiver) if len(_digits(c.phone)) >= 10}


def delivery(log: list | None, who: dict) -> list:
    """notify_log as shown to people: channel, caregiver name (or masked number), status, error."""
    out = []
    for e in log or []:
        d = _digits(e.get("to"))
        name = e.get("name") or who.get(d[-10:]) or (f"••{d[-4:]}" if len(d) >= 4 else "caregiver")
        item = {"channel": e.get("channel"), "name": name, "status": e.get("status")}
        if e.get("error"):
            item["error"] = e["error"]
        out.append(item)
    return out


def alert_dict(a: Alert, names: dict, who: dict | None = None) -> dict:
    return {"id": a.id, "patient_id": a.patient_id, "patient_name": names.get(a.patient_id), "call_id": a.call_id,
            "priority": a.priority, "type": a.type, "message": a.message, "created_at": a.created_at,
            "acknowledged_at": a.acknowledged_at,
            "notified_at": a.notified_at.isoformat() if a.notified_at else None,
            "notify_log": delivery(a.notify_log, who or {})}


@router.get("/alerts")
def list_alerts(patient_id: int | None = None, db: Session = Depends(get_db)):
    q = db.query(Alert)
    if patient_id:
        q = q.filter_by(patient_id=patient_id)
    names = {p.id: p.name for p in db.query(Patient)}
    alerts = sorted(q.all(), key=lambda a: (a.acknowledged_at is not None, PRIO.get(a.priority, 3),
                                            -a.created_at.timestamp()))
    who = caregiver_names(db)
    return [alert_dict(a, names, who) for a in alerts]


@router.post("/alerts/{aid}/ack")
def ack(aid: int, db: Session = Depends(get_db)):
    a = db.get(Alert, aid)
    if not a:
        raise HTTPException(404)
    if not a.acknowledged_at:
        a.acknowledged_at = clock.now()
        db.commit()
    return alert_dict(a, {}, caregiver_names(db))
