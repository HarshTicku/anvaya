"""Serves cached TTS WAVs so Twilio can <Play> them (urgent call to a caregiver)."""
import os
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import settings

router = APIRouter()
KEY = re.compile(r"^[0-9a-f]{40}$")


@router.get("/tts/{key}.wav")
def tts_file(key: str):
    if not KEY.match(key):
        raise HTTPException(404)
    path = os.path.join(settings.audio_dir, "tts", f"{key}.wav")
    if not os.path.isfile(path):
        raise HTTPException(404)
    return FileResponse(path, media_type="audio/wav")
