"""GET /patients/{pid}/live: what the projector view shows."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import clock
from app.db import get_db
from app.models import Alert, Call, Patient
from app.routers.alerts import caregiver_names, delivery
from app.services import scheduler
from app.services.today import today_status

router = APIRouter()


@router.get("/patients/{pid}/live")
def live(pid: int, db: Session = Depends(get_db)):
    p = db.get(Patient, pid)
    if not p:
        raise HTTPException(404, "patient not found")
    now = clock.now()
    q = db.query(Call).filter(Call.patient_id == pid)
    # a live call, else one that ended in the last minute (so its last line stays up briefly), else idle
    c = (q.filter(Call.status.in_(["ringing", "in_progress"])).order_by(Call.id.desc()).first()
         or q.filter(Call.ended_at.isnot(None), Call.ended_at >= now - timedelta(seconds=60))
         .order_by(Call.id.desc()).first())
    call = None
    if c:
        cur = (c.state or {}).get("cur") or {}
        call = {"id": c.id, "status": c.status, "channel": getattr(c, "channel", None) or "browser",
                "step": cur.get("step")}
    lines = [{"speaker": t.get("speaker"), "text": t.get("text"), "text_en": t.get("text_en")}
             for t in ((c.transcript or []) if c else [])[-6:]]
    slot = (c.slot if c and c.slot else None) or ("morning" if now.hour < 15 else "evening")
    meds = [{"name": m["brand"], "status": m["status"]} for m in today_status(db, pid) if m["slot"] == slot]
    a = (db.query(Alert).filter(Alert.patient_id == pid, Alert.priority == "red",
                                Alert.created_at >= now - timedelta(minutes=30))
         .order_by(Alert.id.desc()).first())
    alert = ({"priority": a.priority, "message": a.message,
              "notify_log": delivery(getattr(a, "notify_log", None), caregiver_names(db))} if a else None)
    nxt = scheduler.next_call(db, p)
    return {"patient": {"name": p.name, "language": p.language}, "call": call,
            "next_call": nxt["at"].isoformat() if nxt else None,
            "lines": lines, "meds": meds, "alert": alert}
