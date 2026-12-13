"""WS /voice-live: the browser phone talking to Gemini Live (voice to voice). See services/live_voice.py."""
import re

from fastapi import APIRouter, WebSocket

from app.config import settings
from app.services import live_voice

router = APIRouter()


def _origin_ok(origin: str | None) -> bool:
    """Only the app's own pages may open a session (each one spends the Gemini key)."""
    if not origin:
        return False
    return origin in settings.cors_origins or bool(re.fullmatch(settings.cors_origin_regex, origin))


@router.websocket("/voice-live")
async def voice_live(ws: WebSocket, patient_id: int | None = None, call_id: int | None = None,
                     direction: str = "inbound"):
    if not _origin_ok(ws.headers.get("origin")):
        await ws.close(code=1008)
        return
    if direction not in ("inbound", "outbound"):
        direction = "inbound"
    await live_voice.serve(ws, patient_id=patient_id, call_id=call_id, direction=direction)
