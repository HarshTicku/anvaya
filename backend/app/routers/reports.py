from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Patient
from app.services import insights, report

router = APIRouter()


@router.get("/patients/{pid}/insights")
def get_insights(pid: int, db: Session = Depends(get_db)):
    if not db.get(Patient, pid):
        raise HTTPException(404)
    return insights.build(db, pid)


@router.get("/patients/{pid}/report")
def get_report(pid: int, days: int = 30, db: Session = Depends(get_db)):
    if not db.get(Patient, pid):
        raise HTTPException(404)
    return report.build(db, pid, days)
