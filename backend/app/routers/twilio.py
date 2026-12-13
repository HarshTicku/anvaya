"""Twilio webhooks: call answered (TwiML hand-off to the media stream) and call status updates."""
import logging
from xml.sax.saxutils import quoteattr

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import Response

from app import clock
from app.config import settings
from app.db import get_db
from app.models import Call
from app.services import retries

log = logging.getLogger("anvaya.twilio")
router = APIRouter()
_warned = False
MISS_STATUSES = {"no-answer", "busy", "failed", "canceled"}


async def verify_signature(request: Request) -> None:
    global _warned
    token = settings.twilio_auth_token
    if not token:
        if not _warned:
            log.warning("TWILIO_AUTH_TOKEN not set: Twilio webhook signatures are NOT checked")
            _warned = True
        return
    from twilio.request_validator import RequestValidator
    form = await request.form()
    url = (settings.public_api_url or "").rstrip("/") + request.url.path
    if request.url.query:
        url += "?" + request.url.query
    sig = request.headers.get("X-Twilio-Signature", "")
    if not RequestValidator(token).validate(url, dict(form), sig):
        raise HTTPException(403, "bad Twilio signature")


@router.post("/twilio/voice", dependencies=[Depends(verify_signature)])
def voice(call_id: int, db=Depends(get_db)):
    base = (settings.public_api_url or "").rstrip("/")
    if not base or db.get(Call, call_id) is None:
        log.warning("twilio/voice: %s", "PUBLIC_API_URL not set" if not base else f"unknown call {call_id}")
        return Response('<?xml version="1.0" encoding="UTF-8"?><Response><Hangup/></Response>', media_type="text/xml")
    wss = "wss://" + base.split("://", 1)[-1] + "/twilio/stream"
    xml = ('<?xml version="1.0" encoding="UTF-8"?><Response><Connect>'
           f'<Stream url={quoteattr(wss)}>'
           f'<Parameter name="call_id" value={quoteattr(str(call_id))}/>'
           '</Stream></Connect></Response>')
    return Response(xml, media_type="text/xml")


@router.post("/twilio/status", dependencies=[Depends(verify_signature)])
def status(call_id: int, CallStatus: str = Form(""), db=Depends(get_db)):
    # sync def: runs in a worker thread, so DB work (and alert delivery after commit) never blocks live media streams
    st = CallStatus
    call = db.get(Call, call_id)
    if call is None:
        return Response(status_code=200)
    if st in MISS_STATUSES:
        if call.status == "ringing":
            retries.register_miss(db, call, outcome=st)
    elif st == "completed" and call.status == "ringing":
        # answered but the media stream never started (/voice hung up, WSS failed or refused)
        retries.register_miss(db, call, outcome="no_stream")
    elif st == "completed" and call.status == "in_progress":
        call.status = "completed"
        call.outcome = "hung_up"
        call.ended_at = clock.now()
        db.commit()
    return Response(status_code=200)
