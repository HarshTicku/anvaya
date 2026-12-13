from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from datetime import timedelta

from app import clock
from app.db import get_db
from app.models import Call, Patient
from app.schemas import TurnOut
from app.engine import templates as T
from app.providers import ProviderError, speech
from app.services import retries, scheduler, turns

router = APIRouter()
RING_COOLDOWN = timedelta(seconds=90)


class StartCall(BaseModel):
    patient_id: int
    direction: str = "outbound"
    slot: str | None = None


def default_slot() -> str:
    return "morning" if clock.now().hour < 15 else "evening"


def _call(db: Session, cid: int) -> Call:
    c = db.get(Call, cid)
    if not c:
        raise HTTPException(404, "call not found")
    return c


def call_dict(c: Call) -> dict:
    return {"id": c.id, "patient_id": c.patient_id, "direction": c.direction, "slot": c.slot, "status": c.status,
            "scheduled_at": c.scheduled_at, "attempt": c.attempt, "outcome": c.outcome}


@router.get("/ack/{lang}")
def acks(lang: str):
    if lang not in T.ACKS:
        raise HTTPException(404, "unknown language")
    items = []
    for text in T.ACKS[lang]:
        audio, provider = speech.tts(text, lang)
        items.append({"text": text, "audio_b64": audio, "provider": provider})
    return {"items": items}


@router.post("/calls")
def start_call(body: StartCall, db: Session = Depends(get_db)):
    if not db.get(Patient, body.patient_id):
        raise HTTPException(404, "patient not found")
    c = Call(patient_id=body.patient_id, direction=body.direction,
             slot=body.slot or default_slot(), status="ringing", attempt=1, state={}, transcript=[],
             scheduled_at=clock.now())
    db.add(c)
    db.commit()
    return {"call_id": c.id, "turn": turns.start_call_turn(db, c)}


@router.post("/patients/{pid}/ring")
def ring(pid: int, slot: str | None = None, db: Session = Depends(get_db)):
    p = db.get(Patient, pid)
    if not p:
        raise HTTPException(404, "patient not found")
    if scheduler.has_live_call(db, p):  # a call is already on: never dial a second one
        live = (db.query(Call).filter(Call.patient_id == pid, Call.status.in_(("in_progress", "ringing")),
                                      (Call.status == "in_progress") | Call.twilio_sid.isnot(None))
                .order_by(Call.id.desc()).first())
        if live:
            return call_dict(live)
    if p.call_channel == "phone":
        recent = db.query(Call).filter(Call.patient_id == pid, Call.twilio_sid.isnot(None),
                                       Call.scheduled_at >= clock.now() - RING_COOLDOWN).first()
        if recent:
            raise HTTPException(429, "A phone call was placed in the last 90 seconds; wait before ringing again")
    ringing = db.query(Call).filter_by(patient_id=pid, status="ringing").order_by(Call.id.desc()).first()
    if ringing:  # the phone is already ringing (e.g. the scheduled slot call): don't ring twice
        return call_dict(ringing)
    c = Call(patient_id=pid, direction="outbound", slot=slot or default_slot(), status="ringing", attempt=1,
             state={}, transcript=[], scheduled_at=clock.now())
    db.add(c)
    db.commit()
    if p.call_channel == "phone":
        scheduler.place_phone_call(db, p, c)
        db.refresh(c)
    return call_dict(c)


@router.get("/patients/{pid}/incoming")
def incoming(pid: int, db: Session = Depends(get_db)):
    p = db.get(Patient, pid)
    if not p:
        raise HTTPException(404, "patient not found")
    if p.call_channel == "phone":
        return None  # the server loop dials their real phone; the browser never rings for them
    c = scheduler.ensure_due_calls(db, p) or scheduler.promote_due_retries(db, p)
    return call_dict(c) if c else None


@router.post("/calls/{cid}/accept")
def accept(cid: int, db: Session = Depends(get_db)):
    c = _call(db, cid)
    return {"call_id": c.id, "turn": turns.start_call_turn(db, c)}


@router.post("/calls/{cid}/decline")
def decline(cid: int, db: Session = Depends(get_db)):
    c = _call(db, cid)
    nxt = retries.register_miss(db, c)
    return {"ok": True, "next": call_dict(nxt) if nxt else None}


@router.post("/calls/{cid}/retry-now")
def retry_now(cid: int, db: Session = Depends(get_db)):
    c = _call(db, cid)
    c.status, c.scheduled_at = "ringing", clock.now()
    db.commit()
    return call_dict(c)


@router.post("/calls/{cid}/end")
def end(cid: int, db: Session = Depends(get_db)):
    c = _call(db, cid)
    if c.status in ("in_progress", "ringing"):
        c.status, c.outcome, c.ended_at = "completed", c.outcome or "hung_up", clock.now()
        db.commit()
    return call_dict(c)


# TEMP-LOG (untracked, remove before commit): per-turn timing/debug log -> $ANVAYA_TURN_LOG and stdout
import logging as _tl_logging, os as _tl_os, time as _tl_time  # TEMP-LOG
_tl = _tl_logging.getLogger("anvaya.turnlog")  # TEMP-LOG
if not _tl.handlers:  # TEMP-LOG
    _tl.setLevel(_tl_logging.INFO); _tl.propagate = False  # TEMP-LOG
    _tl.addHandler(_tl_logging.StreamHandler())  # TEMP-LOG
    if _tl_os.environ.get("ANVAYA_TURN_LOG"):  # TEMP-LOG
        _tl_os.makedirs(_tl_os.path.dirname(_tl_os.environ["ANVAYA_TURN_LOG"]), exist_ok=True)  # TEMP-LOG
        _fh = _tl_logging.FileHandler(_tl_os.environ["ANVAYA_TURN_LOG"])  # TEMP-LOG
        _fh.setFormatter(_tl_logging.Formatter("%(asctime)s %(message)s")); _tl.addHandler(_fh)  # TEMP-LOG


@router.post("/calls/{cid}/turn", response_model=TurnOut)
def turn(cid: int, audio: UploadFile | None = File(None), text: str | None = Form(None),
               stt_provider: str | None = Form(None), event: str = Form("speech"),
               speech_score: float | None = Form(None), amend: bool = Form(False),
               db: Session = Depends(get_db)):
    c = _call(db, cid)
    wav = audio.file.read() if audio is not None else None
    try:
        # sync def: FastAPI runs it in a worker thread, so slow STT/LLM/TTS never blocks dashboard polling
        return turns.run_turn(db, c, wav=wav, text=text, stt_provider=stt_provider, event=event,
                              speech_score=speech_score, amend=amend)
    except turns.CallNotActive:
        raise HTTPException(409, "call not in progress")
    except ProviderError:
        raise HTTPException(424, "no_server_stt")


@router.get("/calls/{cid}")
def get_call(cid: int, db: Session = Depends(get_db)):
    c = _call(db, cid)
    return {**call_dict(c), "transcript": c.transcript}
