"""One turn pipeline for every channel (browser /turn and the phone): audio/text in, TurnOut out."""
import logging
import re
import time

from sqlalchemy.orm import Session

from app import clock
from app.config import settings
from app.engine.call_engine import CallEngine
from app.models import Call, Patient
from app.providers import speech
from app.schemas import TurnOut
from app.services import translate_later, undo

log = logging.getLogger("anvaya.turns")


class CallNotActive(Exception):
    pass


def _ms(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


def _finalize(turn: TurnOut, fmt: str) -> TurnOut:
    turn.audio_b64, turn.tts_provider = speech.tts(turn.line, turn.language, fmt)
    return turn


def start_call_turn(db: Session, call: Call, *, tts_format: str = "wav") -> TurnOut:
    # One conversation at a time: any other call still ringing for this patient is now moot.
    for other in db.query(Call).filter(Call.patient_id == call.patient_id, Call.status == "ringing", Call.id != call.id):
        other.status, other.outcome, other.ended_at = "completed", "superseded", clock.now()
    db.commit()
    return _finalize(CallEngine(db, call).start(), tts_format)


def run_turn(db: Session, call: Call, *, wav: bytes | None = None, text: str | None = None,
             stt_provider: str | None = None, event: str = "speech", speech_score: float | None = None,
             amend: bool = False, tts_format: str = "wav") -> TurnOut:
    from app.routers import call_audio
    if amend:
        # The patient kept talking after a pause: this audio is their WHOLE sentence. Revert what the
        # first half did (it may even have ended the call) before handling the full sentence.
        undo.undo_last(db, call)
    if call.status != "in_progress":
        raise CallNotActive()
    t0 = time.perf_counter()
    patient_text, provider, conf = call_audio.resolve_text(db, call, wav, text, stt_provider, event)
    stt_ms = _ms(t0)
    confirmed_speech = speech_score is not None and speech_score >= 0.6
    if wav is not None and event == "speech" and not confirmed_speech and not re.search(r"\w", patient_text or ""):
        # STT heard no words (cough, fan, door): don't answer, don't log — just keep listening.
        # (If the VAD was sure it was speech, fall through so Anvaya re-asks instead.)
        p = db.get(Patient, call.patient_id)
        return TurnOut(call_id=call.id, line="", line_en="", step=((call.state or {}).get("cur") or {}).get("step", ""),
                       listen=True, ended=False, language=p.language, stt_provider=provider)
    t1 = time.perf_counter()
    journal = undo.TurnJournal(db, call)
    t = CallEngine(db, call).handle(patient_text, event=event, confidence=conf)
    journal.finish()
    if patient_text:
        translate_later.schedule(call.id)
    t.patient_text, t.stt_provider = patient_text, provider
    understand_ms = _ms(t1)
    t2 = time.perf_counter()
    _finalize(t, tts_format)
    if settings.turn_log:
        log.info("turn call=%s event=%s stt=%dms understand=%dms tts=%dms", call.id, event, stt_ms, understand_ms, _ms(t2))
    return t
