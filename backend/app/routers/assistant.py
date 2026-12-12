"""The family's voice assistant: ask by voice or text, get a summary, propose changes, apply after a yes."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.providers import ProviderError, speech
from app.routers.patients import get_patient, patient_dict
from app.schemas import CareAction
from app.services import assistant

router = APIRouter(prefix="/assistant")


def _voice(text: str, lang: str, speak: bool) -> dict:
    audio, provider = speech.tts(text, lang) if speak and text else (None, None)
    return {"audio_b64": audio, "tts_provider": provider}


@router.post("/{pid}/ask")
def ask(pid: int, audio: UploadFile | None = File(None), text: str | None = Form(None), lang: str = Form("en"),
        speak: bool = Form(True), db: Session = Depends(get_db)):
    """One request, spoken (audio) or typed (text). Changes come back as proposals; nothing is changed here."""
    p = get_patient(db, pid)
    lang = lang if lang in assistant.LANGS else "en"
    heard, stt_provider = (text or "").strip(), "text"
    if audio is not None:
        hints = [m.brand for m in p.medicines if m.active]
        try:
            heard, stt_provider = speech.stt(audio.file.read(), lang, hints)
        except ProviderError:
            raise HTTPException(424, "no_server_stt")
    parsed = assistant.understand(db, p, heard)
    out = assistant.respond(db, p, parsed, lang)
    return {"heard": heard, "stt_provider": stt_provider, **out, **_voice(out["reply"], lang, speak)}


class ApplyIn(BaseModel):
    actions: list[CareAction]
    lang: str = "en"
    speak: bool = True


@router.post("/{pid}/apply")
def apply(pid: int, body: ApplyIn, db: Session = Depends(get_db)):
    """Apply changes the family confirmed. Returns the undo actions and the updated patient."""
    p = get_patient(db, pid)
    out = assistant.apply(db, p, body.actions, body.lang)
    return {**out, **_voice(out["reply"], body.lang, body.speak), "patient": patient_dict(db, p)}


@router.get("/{pid}/summary")
def summary(pid: int, period: str = "today", lang: str = "en", speak: bool = True, db: Session = Depends(get_db)):
    if period not in ("today", "week", "month"):
        raise HTTPException(422, "period must be today, week or month")
    p = get_patient(db, pid)
    s = assistant.summary(db, p, period, lang)
    return {"summary": s, "reply": s["text"], **_voice(s["text"], lang if lang in assistant.LANGS else "en", speak)}
