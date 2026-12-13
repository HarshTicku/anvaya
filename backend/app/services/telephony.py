"""Twilio REST: dial patients, hang up, play a message to a caregiver, WhatsApp.

With TWILIO_FAKE=1 nothing touches the network: every action is logged and appended to FAKE_LOG.
"""
import itertools
import logging
import re

from app.config import settings
from app.models import Call

log = logging.getLogger("anvaya.telephony")

FAKE_LOG: list[dict] = []
_fake_n = itertools.count(1)


def _fake(kind: str, prefix: str = "CA", **fields) -> str:
    sid = f"{prefix}fake{next(_fake_n)}"
    FAKE_LOG.append({"kind": kind, "sid": sid, **fields})
    log.info("TWILIO_FAKE %s %s", kind, fields)
    return sid


def e164(phone: str) -> str | None:
    s = re.sub(r"[\s\-().]", "", phone or "")
    digits = s[1:] if s.startswith("+") else s
    if not s.startswith("+") or not digits.isdigit() or not 10 <= len(digits) <= 15:
        return None
    allowed = [x.strip() for x in (settings.allowed_dial_prefixes or "").split(",") if x.strip()]
    if allowed and not any(s.startswith(a) for a in allowed):
        log.warning("refusing to dial a number outside ALLOWED_DIAL_PREFIXES (%s)", ",".join(allowed))
        return None
    return s


def _client():
    from twilio.http.http_client import TwilioHttpClient
    from twilio.rest import Client
    return Client(settings.twilio_api_key_sid, settings.twilio_api_key_secret, settings.twilio_account_sid,
                  http_client=TwilioHttpClient(timeout=settings.twilio_http_timeout_s))


def _base() -> str:
    return (settings.public_api_url or "").rstrip("/")


def place_call(call: Call, to: str) -> str:
    if settings.twilio_fake:
        return _fake("call", to=to, call_id=call.id)
    base = _base()
    c = _client().calls.create(
        to=to, from_=settings.twilio_from_number,
        url=f"{base}/twilio/voice?call_id={call.id}",
        status_callback=f"{base}/twilio/status?call_id={call.id}",
        status_callback_event=["initiated", "ringing", "answered", "completed"],
        timeout=45)
    return c.sid


def hangup(sid: str) -> None:
    if settings.twilio_fake:
        _fake("hangup", sid_target=sid)
        return
    try:
        _client().calls(sid).update(status="completed")
    except Exception as e:  # already ended, bad creds, network: never break the caller
        log.warning("hangup %s failed: %s", sid, e)


def play_call(to: str, twiml: str) -> str:
    if settings.twilio_fake:
        return _fake("play_call", to=to, twiml=twiml)
    c = _client().calls.create(to=to, from_=settings.twilio_from_number, twiml=twiml, timeout=45)
    return c.sid


def send_whatsapp(to: str, body: str) -> str:
    num = e164(to) or to
    if settings.twilio_fake:
        return _fake("whatsapp", prefix="SM", to=num, body=body)
    m = _client().messages.create(from_=settings.twilio_whatsapp_from, to="whatsapp:" + num, body=body)
    return m.sid
