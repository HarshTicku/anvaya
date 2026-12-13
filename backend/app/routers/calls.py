import re

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import clock
from app.db import get_db
from app.engine.call_engine import PAUSE_MS, CallEngine
from app.models import Call, Patient
from app.schemas import TurnOut
from app.engine import templates as T
from app.providers import speech
from app.services import retries, scheduler, translate_later, undo

router = APIRouter()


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


def finalize(turn: TurnOut) -> TurnOut:
    turn.audio_b64, turn.tts_provider = speech.tts(turn.line, turn.language)
    return turn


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
    return {"call_id": c.id, "turn": finalize(CallEngine(db, c).start())}


@router.post("/patients/{pid}/ring")
def ring(pid: int, slot: str | None = None, db: Session = Depends(get_db)):
    ringing = db.query(Call).filter_by(patient_id=pid, status="ringing").order_by(Call.id.desc()).first()
    if ringing:  # the phone is already ringing (e.g. the scheduled slot call): don't ring twice
        return call_dict(ringing)
    c = Call(patient_id=pid, direction="outbound", slot=slot or default_slot(), status="ringing", attempt=1,
             state={}, transcript=[], scheduled_at=clock.now())
    db.add(c)
    db.commit()
    return call_dict(c)


@router.get("/patients/{pid}/incoming")
def incoming(pid: int, db: Session = Depends(get_db)):
    p = db.get(Patient, pid)
    if not p:
        raise HTTPException(404, "patient not found")
    c = scheduler.ensure_due_calls(db, p)
    if not c:
        c = (db.query(Call).filter(Call.patient_id == pid, Call.status == "scheduled", Call.scheduled_at <= clock.now())
             .order_by(Call.scheduled_at).first())
        if c:
            c.status, c.scheduled_at = "ringing", clock.now()  # ring timeout counts from now
            db.commit()
    return call_dict(c) if c else None


@router.post("/calls/{cid}/accept")
def accept(cid: int, db: Session = Depends(get_db)):
    c = _call(db, cid)
    # One conversation at a time: any other call still ringing for this patient is now moot.
    for other in db.query(Call).filter(Call.patient_id == c.patient_id, Call.status == "ringing", Call.id != c.id):
        other.status, other.outcome, other.ended_at = "completed", "superseded", clock.now()
    db.commit()
    return {"call_id": c.id, "turn": finalize(CallEngine(db, c).start())}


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
    if amend:
        # The patient kept talking after a pause: this audio is their WHOLE sentence. Revert what the
        # first half did (it may even have ended the call) before handling the full sentence.
        undo.undo_last(db, c)
    if c.status != "in_progress":
        raise HTTPException(409, "call not in progress")
    from app.routers import call_audio
    _t0 = _tl_time.perf_counter()  # TEMP-LOG
    _step_before = ((c.state or {}).get("cur") or {}).get("step")  # TEMP-LOG
    # sync def: FastAPI runs it in a worker thread, so slow STT/LLM/TTS never blocks dashboard polling
    patient_text, provider, conf = call_audio.resolve_text(db, c, audio, text, stt_provider, event)
    _t_stt = _tl_time.perf_counter()  # TEMP-LOG
    confirmed_speech = speech_score is not None and speech_score >= 0.6
    if audio is not None and event == "speech" and not confirmed_speech and not re.search(r"\w", patient_text or ""):
        # STT heard no words (cough, fan, door): don't answer, don't log — just keep listening.
        # (If the browser's VAD was sure it was speech, fall through so Anvaya re-asks instead.)
        p = db.get(Patient, c.patient_id)
        _tl.info(f"[turn] call={c.id} step={_step_before} event={event} IGNORED no-words stt={provider} heard={patient_text!r} score={speech_score} stt_ms={(_t_stt-_t0)*1000:.0f}")  # TEMP-LOG
        step = ((c.state or {}).get("cur") or {}).get("step", "")
        return TurnOut(call_id=c.id, line="", line_en="", step=step, listen=True, pause_ms=PAUSE_MS.get(step, 1500),
                       ended=False, language=p.language, stt_provider=provider)
    journal = undo.TurnJournal(db, c)
    t = CallEngine(db, c).handle(patient_text, event=event, confidence=conf)
    journal.finish()
    if patient_text:
        translate_later.schedule(c.id)
    t.patient_text, t.stt_provider = patient_text, provider
    _t_nlu = _tl_time.perf_counter()  # TEMP-LOG
    out = finalize(t)
    _t_tts = _tl_time.perf_counter()  # TEMP-LOG
    _tl.info(f"[turn] call={c.id} step={_step_before}->{t.step} event={event} stt={provider} heard={patient_text!r} "  # TEMP-LOG
             f"score={speech_score} | stt={(_t_stt-_t0)*1000:.0f}ms understand={(_t_nlu-_t_stt)*1000:.0f}ms "  # TEMP-LOG
             f"tts={(_t_tts-_t_nlu)*1000:.0f}ms({out.tts_provider}) total={(_t_tts-_t0)*1000:.0f}ms | said={t.line!r} ended={t.ended}")  # TEMP-LOG
    return out


@router.get("/calls/{cid}")
def get_call(cid: int, db: Session = Depends(get_db)):
    c = _call(db, cid)
    return {**call_dict(c), "transcript": c.transcript}
