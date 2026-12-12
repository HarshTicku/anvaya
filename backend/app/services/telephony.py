"""Twilio REST: dial patients, hang up, play a message to a caregiver. Filled by Task 5."""
from app.models import Call


def e164(phone: str) -> str | None:
    raise NotImplementedError


def place_call(call: Call, to: str) -> str:
    raise NotImplementedError


def hangup(sid: str) -> None:
    raise NotImplementedError


def play_call(to: str, twiml: str) -> str:
    raise NotImplementedError
