import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app import locales

# ---------- NLU ----------
Intent = Literal["yes", "no", "later", "taken", "not_taken", "partial", "pending", "reason", "wellbeing",
                 "number", "correction", "concern", "off_topic", "dont_know", "unclear"]
Status = Literal["taken", "missed", "partial", "pending", "unclear"]
Reason = Literal["forgot", "side_effect", "ran_out", "felt_fine", "other", "refused", "vague"]
Expect = Literal["yes_no", "dose", "reason", "since", "wellbeing", "number", "confirm", "concern", "same_reason", "emergency"]


class NLUCore(BaseModel):
    """What the LLM returns during a call (kept small: fewer output tokens = faster turns)."""
    intent: Intent
    medicine_id: int | None = None
    status: Status | None = None
    reason: Reason | None = None
    symptoms: list[str] = Field(default_factory=list)
    value: float | None = None
    confidence: float = 0.0
    wellbeing_ok: bool | None = None
    evidence: str | None = None  # patient's exact words for an emergency symptom (verified against the sentence)
    extra: str | None = None    # English note of anything said beyond answering the question
    extra_topic: Literal["symptom", "pain", "medicine", "sleep", "food", "mood", "health_other", "not_health"] | None = None


class NLUResult(NLUCore):
    """NLUCore + English fields. During a call these stay empty; translate_later fills quotes afterwards."""
    translation_en: str | None = None
    source: str | None = None  # "offline" when the keyword classifier answered because no LLM could


class MedInfo(BaseModel):
    id: int
    brand: str
    generic: str = ""
    purpose: str = ""
    look: str = ""
    aliases: list[str] = Field(default_factory=list)


class NLUContext(BaseModel):
    language: str
    expect: Expect
    medicines: list[MedInfo] = Field(default_factory=list)
    current_medicine_id: int | None = None
    question: str = ""


# ---------- API ----------
class MedicineIn(BaseModel):
    brand: str
    generic: str = ""
    purpose: str = ""
    look_hi: str = ""
    look_ta: str = ""
    look_mr: str = ""
    look_en: str = ""
    looks: dict[str, str] = Field(default_factory=dict)  # any language, e.g. {"bn": "..."}
    dose: str = ""
    times: list[Literal["morning", "evening"]] = ["morning"]
    stock: int = 0
    aliases: list[str] = Field(default_factory=list)


class MedicinePatch(BaseModel):
    brand: str | None = None
    generic: str | None = None
    purpose: str | None = None
    look_hi: str | None = None
    look_ta: str | None = None
    look_mr: str | None = None
    look_en: str | None = None
    looks: dict[str, str] | None = None
    dose: str | None = None
    times: list[Literal["morning", "evening"]] | None = None
    stock: int | None = None
    aliases: list[str] | None = None
    active: bool | None = None


class PatientPatch(BaseModel):
    conditions: list[str] | None = None
    notes: str | None = None
    call_times: dict[str, str] | None = None
    limits: dict[str, float] | None = None
    language: str | None = None
    phone: str | None = None
    call_channel: Literal["browser", "phone"] | None = None

    @field_validator("language")
    @classmethod
    def known_language(cls, v):
        if v is not None and v not in locales.ALL:
            raise ValueError(f"unknown language; have {', '.join(locales.ALL)}")
        return v

    @field_validator("call_times")
    @classmethod
    def _hhmm(cls, v):
        for slot, t in (v or {}).items():
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(t)):
                raise ValueError(f"call time for {slot!r} must be HH:MM (00:00-23:59)")
        return v


class TurnOut(BaseModel):
    call_id: int
    line: str
    line_en: str
    step: str
    listen: bool
    ended: bool
    language: str = "hi"
    pause_ms: int = 1500  # quiet that ends the patient's answer to this question
    audio_b64: str | None = None
    tts_provider: str | None = None
    patient_text: str | None = None
    stt_provider: str | None = None
    outcome: str | None = None
    timings: dict | None = None  # where this turn's time went (ms): stt / understand / tts / db / each AI call


# ---------- Family voice assistant ----------
CareKind = Literal["set_stock", "add_stock", "set_call_time", "set_med_times", "set_dose", "add_medicine",
                   "remove_medicine", "restore_medicine", "set_limit", "ring_now"]
Slot = Literal["morning", "evening"]


class CareAction(BaseModel):
    """One change the family asked for. Proposed first, applied only after they confirm."""
    kind: CareKind
    medicine_id: int | None = None
    value: float | None = None          # stock count / tablets added / alert limit
    slot: Slot | None = None            # which daily call
    time: str | None = None             # HH:MM
    times: list[Slot] | None = None     # when a medicine is taken
    dose: str | None = None
    name: str | None = None             # a new medicine's name
    limit: Literal["sugar_min", "sugar_max", "bp_sys_min", "bp_sys_max"] | None = None


class CareParse(BaseModel):
    """What the family member asked for: a summary, some changes, or a yes/no to the changes proposed."""
    intent: Literal["summary", "change", "confirm", "cancel", "unclear"]
    period: Literal["today", "week", "month"] | None = None
    actions: list[CareAction] = Field(default_factory=list)
    confidence: float = 0.0
