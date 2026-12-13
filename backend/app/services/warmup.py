"""Pre-generate Anvaya's most common lines per patient so calls don't wait on TTS."""
import logging
import threading

from app.config import settings
from app.db import SessionLocal
from app.engine import templates as T
from app.models import Patient
from app.providers import speech

log = logging.getLogger("anvaya.warmup")


def lines_for(p: Patient) -> list[str]:
    lang = p.language
    cg = p.caregivers[0] if p.caregivers else None
    rel = cg.relation if cg and cg.relation in ("son", "daughter") else "other"
    common = {"relation_word": T.RELATION_WORD[lang][rel], "relation_en": T.RELATION_WORD["en"][rel]}
    out = []
    for slot in ("morning", "evening"):
        out.append(T.line(lang, "greeting_outbound", honorific=p.honorific, slot_word=T.SLOT_WORD[lang][slot], **common)[0])
    out.append(T.line(lang, "greeting_inbound", honorific=p.honorific, **common)[0])
    for m in p.medicines:
        if m.active:
            out.append(T.line(lang, "ask_dose", brand=m.brand, look=m.look(lang), **common)[0])
            out.append(T.line(lang, "ask_dose_simple", brand=m.brand, look=m.look(lang), look_en=m.look_en, **common)[0])
            out.append(T.line(lang, "ask_reason_again", brand=m.brand, look=m.look(lang), look_en=m.look_en, **common)[0])
            out.append(T.line(lang, "ask_reason_same", brand=m.brand, look=m.look(lang), look_en=m.look_en, **common)[0])
    for key in ("ask_reason", "ask_reason_vague", "refused_ok", "ask_since", "ask_sleep", "ask_appetite", "wellbeing_followup", "red_flag",
                "anything_else", "anything_else_q", "extra_noted", "health_only", "concern_recorded", "bye_later", "bye_silence", "ran_out_ok"):
        out.append(T.line(lang, key, **common)[0])
    for slot in ("morning", "evening"):
        words, _ = T.close_time_words(lang, slot, (p.call_times or {}).get(slot, "08:00"))
        for key in ("close_next", "close_next_plain"):
            out.append(T.line(lang, key, next_time=words, **common)[0])
    for word in T.SYMPTOM_WORD.get(lang, T.SYMPTOM_WORD["en"]).values():
        out.append(T.line(lang, "confirm_flag", symptom_word=word[:1].upper() + word[1:])[0])
    return out


def urgent_lines_for(p: Patient) -> list[str]:
    """Played to the family as WAV via <Play>; never needed in phone format."""
    lang = p.language
    return [T.line(lang, "caregiver_urgent", honorific=p.honorific, symptom_word=word)[0]
            for word in set(T.SYMPTOM_WORD.get(lang, T.SYMPTOM_WORD["en"]).values())]


def _run():
    try:
        with SessionLocal() as db:
            for p in db.query(Patient).all():
                patient_lines = lines_for(p) + T.ACKS.get(p.language, [])
                urgent = urgent_lines_for(p) if settings.twilio_ready() else []
                for text in patient_lines + urgent:
                    speech.tts(text, p.language)
                if settings.twilio_ready():
                    for text in patient_lines:
                        speech.tts(text, p.language, fmt="ulaw8k")
        log.info("TTS warm-up done")
    except Exception as e:  # noqa: BLE001
        log.warning("TTS warm-up failed: %s", e)


def start() -> None:
    if speech.tts_provider() != "browser":
        threading.Thread(target=_run, daemon=True).start()
