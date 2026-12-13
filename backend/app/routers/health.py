from fastapi import APIRouter

from app.config import settings
from app.providers import llm, speech

router = APIRouter()


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/health/providers")
def providers():
    warnings = []
    if settings.twilio_ready() and not settings.twilio_fake and not settings.twilio_auth_token:
        warnings.append("TWILIO_AUTH_TOKEN not set: webhooks and media stream are unauthenticated")
    return {"warnings": warnings, "stt": speech.stt_providers(), "tts": speech.tts_provider(),
            "nlu": llm.name(),
            "telephony": settings.twilio_ready(),
            "whatsapp": settings.whatsapp_ready(),
            "public_url": settings.public_api_url or None,
            "signature_check": bool(settings.twilio_auth_token),
            "twilio_fake": settings.twilio_fake}
