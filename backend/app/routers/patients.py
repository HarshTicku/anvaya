from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import clock
from app.db import get_db
from app.models import Alert, Call, DoseEvent, Medicine, Patient, Symptom
from app.schemas import MedicineIn, MedicinePatch, PatientPatch
from app.services import stock
from app.services import scheduler
from app.services.today import today_status

router = APIRouter()


def med_dict(m: Medicine) -> dict:
    return {"id": m.id, "brand": m.brand, "generic": m.generic, "purpose": m.purpose, "dose": m.dose,
            "look_hi": m.look_hi, "look_ta": m.look_ta, "look_mr": m.look_mr, "look_en": m.look_en,
            "times": m.times, "stock": m.stock, "aliases": m.aliases, "active": m.active}


def patient_dict(db: Session, p: Patient) -> dict:
    meds = [m for m in p.medicines if m.active]
    return {
        "id": p.id, "name": p.name, "honorific": p.honorific, "language": p.language, "city": p.city,
        "age": p.age, "phone": p.phone, "call_channel": p.call_channel, "conditions": p.conditions, "notes": p.notes,
        "next_call": scheduler.next_call(db, p), "call_times": p.call_times, "limits": p.limits,
        "caregivers": [{"id": c.id, "name": c.name, "relation": c.relation, "city": c.city} for c in p.caregivers],
        "medicines": [med_dict(m) for m in meds],
        "forecast": [stock.forecast(m) for m in meds],
        "today": today_status(db, p.id),
        "unacked_alerts": db.query(Alert).filter_by(patient_id=p.id, acknowledged_at=None).count(),
    }


def get_patient(db: Session, pid: int) -> Patient:
    p = db.get(Patient, pid)
    if not p:
        raise HTTPException(404, "patient not found")
    return p


@router.get("/patients")
def list_patients(db: Session = Depends(get_db)):
    for p in db.query(Patient):
        scheduler.ensure_due_calls(db, p)
    return [patient_dict(db, p) for p in db.query(Patient).order_by(Patient.id)]


@router.get("/patients/{pid}")
def read_patient(pid: int, db: Session = Depends(get_db)):
    return patient_dict(db, get_patient(db, pid))


@router.patch("/patients/{pid}")
def patch_patient(pid: int, body: PatientPatch, db: Session = Depends(get_db)):
    p = get_patient(db, pid)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    db.commit()
    return patient_dict(db, p)


@router.get("/patients/{pid}/timeline")
def timeline(pid: int, days: int = 14, db: Session = Depends(get_db)):
    get_patient(db, pid)
    today = clock.now().date()
    start = today - timedelta(days=days - 1)
    out = {start + timedelta(days=i): {"date": (start + timedelta(days=i)).isoformat(), "symptoms": [],
                                         "doses": {"taken": 0, "missed": 0, "partial": 0, "unclear": 0, "pending": 0}}
           for i in range(days)}
    for s in db.query(Symptom).filter(Symptom.patient_id == pid):
        d = s.created_at.date()
        if d in out:
            out[d]["symptoms"].append({"name": s.name, "kind": s.kind, "quote": s.quote, "quote_en": s.quote_en})
    for e in db.query(DoseEvent).filter(DoseEvent.patient_id == pid, DoseEvent.date >= start):
        if e.date in out:
            out[e.date]["doses"][e.status] = out[e.date]["doses"].get(e.status, 0) + 1
    return list(out.values())


@router.get("/patients/{pid}/calls")
def calls(pid: int, limit: int = 20, db: Session = Depends(get_db)):
    q = db.query(Call).filter_by(patient_id=pid).order_by(Call.id.desc()).limit(limit)
    return [{"id": c.id, "direction": c.direction, "slot": c.slot, "status": c.status, "attempt": c.attempt,
             "scheduled_at": c.scheduled_at, "started_at": c.started_at, "ended_at": c.ended_at,
             "outcome": c.outcome, "transcript": c.transcript} for c in q]


@router.post("/patients/{pid}/medicines")
def add_medicine(pid: int, body: MedicineIn, db: Session = Depends(get_db)):
    get_patient(db, pid)
    m = Medicine(patient_id=pid, **body.model_dump())
    db.add(m)
    db.commit()
    return med_dict(m)


@router.patch("/medicines/{mid}")
def patch_medicine(mid: int, body: MedicinePatch, db: Session = Depends(get_db)):
    m = db.get(Medicine, mid)
    if not m:
        raise HTTPException(404)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(m, k, v)
    db.commit()
    return med_dict(m)


@router.delete("/medicines/{mid}")
def delete_medicine(mid: int, db: Session = Depends(get_db)):
    m = db.get(Medicine, mid)
    if not m:
        raise HTTPException(404)
    m.active = False
    db.commit()
    return {"ok": True}
