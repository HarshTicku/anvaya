"""Deterministic call script. The engine decides every question; NLU only reads answers.

State (call.state):
  cur: {"step": str, "med": int|None}     current question
  queue: [{"step", "med"}]                 questions still to ask
  reask: int, silence: int
  answers: {med_id: {"status", "reason", "symptom"}}
  symptom_id: int|None
"""
import copy

from sqlalchemy import event as sa_event
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app import clock
from app.config import settings
from app.engine.ack import safe_ack
from app.engine import keywords as kw
from app.engine import nlu
from app.engine import templates as T
from app.models import Alert, Call, DoseEvent, Medicine, Patient, StockCheck, Symptom
from app.schemas import MedInfo, NLUContext, NLUResult, TurnOut
from app.services import retries, stock

LOW_CONF = 0.6
RED_FLAG_NAMES = set(kw.RED_FLAGS)
EXPECT = {"greeting": "yes_no", "dose": "dose", "reason": "reason", "reason_same": "same_reason", "since": "since",
          "wellbeing_sleep": "wellbeing", "wellbeing_appetite": "wellbeing", "wellbeing_followup": "concern",
          "greeting_inbound": "concern", "anything_else": "concern", "confirm_flag": "emergency"}
# How long a pause ends the answer: short for yes/no, long for open questions (others: 1.5 s).
PAUSE_MS = {"greeting": 1000, "dose": 1000, "reason_same": 1000, "confirm_flag": 1500,
            "since": 1500, "wellbeing_sleep": 1500, "wellbeing_appetite": 1500,
            "reason": 2200, "wellbeing_followup": 2200, "anything_else": 2200, "greeting_inbound": 2200}
VAGUE_WORDS = 4  # a bad sleep/appetite answer this short ("kharab thi") gets one follow-up question
# Steps whose answer is free text about how they feel: a remark there is the answer, not a side note.
FREE_TEXT_STEPS = {"reason", "since", "wellbeing_sleep", "wellbeing_appetite", "wellbeing_followup",
                   "greeting_inbound", "anything_else"}
RED_FLAG_EN = {"chest_pain": "chest pain", "breathlessness": "breathlessness", "fainting": "fainting",
               "confusion": "confusion", "blood_in_cough": "blood in cough", "sugar_high": "high sugar reading",
               "sugar_low": "low sugar reading", "bp_high": "high BP reading", "bp_low": "low BP reading"}


class CallEngine:
    def __init__(self, db, call: Call):
        self.db = db
        self.call = call
        self.patient: Patient = db.get(Patient, call.patient_id)
        self.lang = self.patient.language
        self.state = copy.deepcopy(call.state or {})
        self._prefix: list[tuple[str, str]] = []

    # ------------------------------------------------------------------ public
    def start(self) -> TurnOut:
        c = self.call
        c.status, c.started_at = "in_progress", clock.now()
        if c.direction == "inbound":
            first = {"step": "greeting_inbound", "med": None}
        else:
            first = {"step": "greeting", "med": None}
        self.state.update(cur=first, queue=[], reask=0, silence=0, answers={}, symptom_id=None)
        return self._ask()

    def handle(self, text: str | None, event: str = "speech", confidence: float = 1.0) -> TurnOut:
        text = (text or "").strip()
        if event != "speech" and self.state["cur"]["step"] == "confirm_flag":
            return self._red_flag_end(**self.state["pending"])   # no answer to "is it happening now?" counts as yes
        if event == "silence":
            return self._silence()
        if event == "noisy":
            self._say("noisy")
            return self._ask()
        self.state["silence"] = 0
        cur = self.state["cur"]
        r = nlu.classify(text, self._ctx(cur))
        self._log("patient", text, r.translation_en)

        if cur["step"] == "confirm_flag":
            return self._confirm_answer(text, r, confidence)
        flag = self._red_flag(text, r)
        if flag:
            if flag in self.state.get("denied_flags", []):   # said no, then brought it up again: believe it
                return self._red_flag_end(flag, text, r.translation_en)
            return self._ask_flag(flag, text, r)
        if r.intent == "correction" and r.medicine_id and r.status:
            self._apply_correction(r.medicine_id, r.status, kw.detect_slot(text) or self.call.slot)
            return self._ask()
        self._note_extra(text, r, cur)
        if r.intent == "off_topic" and cur["step"] in ("greeting_inbound", "anything_else"):
            return self._not_health()
        if cur["step"] == "reason":
            return self._reason_answer(text, r, confidence)
        if cur["step"] == "reason_same":
            return self._same_reason_answer(text, r, confidence)
        if r.intent == "off_topic":   # unrelated answer: ask once more, then move on (never taken as "fine")
            if self.state.get("reask", 0) >= 1:   # second time off track: move on, never loop
                return self._low_confidence(text)
            self.state["reask"] = 1
            if cur["step"] == "dose":            # ask the unanswered question once more, simply
                return self._emit("ask_dose_simple", **self._pill(cur["med"]))
            return self._ask()
        if confidence < LOW_CONF or r.confidence < LOW_CONF or r.intent == "unclear":
            return self._low_confidence(text)
        self.state["reask"] = 0
        return getattr(self, f"_on_{cur['step']}")(text, r)

    def _note_extra(self, text: str, r: NLUResult, cur: dict) -> None:
        """Something said beyond the question (knee pain, a worry, news): save it for the family and the
        doctor report, acknowledge it in one sentence, and let the call carry on."""
        if cur["step"] in FREE_TEXT_STEPS:
            return  # there, the remark IS the answer and its handler records it
        syms = [s for s in r.symptoms if s not in RED_FLAG_NAMES]
        health_extra = r.extra and r.extra_topic and r.extra_topic != "not_health"
        if not (health_extra or syms):
            return  # nothing health-related beyond the answer (unrelated chit-chat is ignored)
        note = r.extra or r.translation_en or text
        self._symptom(syms[0] if syms else "note", "concern", text, note)
        self._alert("normal", "concern", f"Patient mentioned: \"{note}\"")
        self._ack(r, fallback="extra_noted")

    def _pill(self, med_id) -> dict:
        m = self._med(med_id)
        return {"brand": m.brand, "look": m.look(self.lang), "look_en": m.look_en}

    # ------------------------------------------------------------------ step handlers
    def _on_greeting(self, text, r: NLUResult):
        if r.intent in ("later", "no"):
            retries.schedule_retry(self.db, self.patient.id, self.call.slot, 30, attempt=self.call.attempt + 1)
            return self._end("bye_later", outcome="later")
        self.state["queue"] = self._build_queue()
        return self._next()

    def _on_dose(self, text, r: NLUResult):
        m = self._med(self.state["cur"]["med"])
        status = r.status or {"yes": "taken", "taken": "taken", "no": "missed", "not_taken": "missed",
                              "partial": "partial", "pending": "pending"}.get(r.intent)
        if status is None:
            return self._low_confidence(text)
        self._save_dose(m, status)
        if status in ("missed", "partial") and r.reason not in (None, "other", "vague"):
            # "Nahi li, khatam ho gayi thi": the reason is already said — don't ask "Kyun reh gayi?"
            self.state["cur"] = {"step": "reason", "med": m.id}
            return self._on_reason(text, r)
        if status in ("missed", "partial"):
            step = "reason_same" if self.state.get("last_reason") else "reason"
            self.state["queue"].insert(0, {"step": step, "med": m.id})
        elif status == "pending":
            retries.schedule_recheck(self.db, self.call, [m.id])
            self._say("pending_ok")
        return self._next()

    def _clear_reason(self, r: NLUResult, confidence: float) -> str | None:
        """The cause the patient actually gave, or None if the answer was vague, unrelated or not understood."""
        if confidence < LOW_CONF or r.confidence < LOW_CONF or r.intent in ("off_topic", "unclear", "dont_know"):
            return None
        return None if r.reason == "vague" else r.reason

    def _reason_answer(self, text, r: NLUResult, confidence: float):
        """One follow-up to get a real reason; after that, keep their words and tell the family."""
        if self._clear_reason(r, confidence):
            return self._on_reason(text, r)
        cur = self.state["cur"]
        m = self._med(cur["med"])
        if not cur.get("followup"):
            if r.intent == "off_topic":
                self._note_extra(text, r, {"step": "unrelated"})   # a health remark is still worth passing on
            cur.update(followup="ask_reason_again" if r.intent == "off_topic" else "ask_reason_vague", first=text)
            return self._ask()
        words = f"{cur['first']} / {text}"
        self._save_reason(m, "not_given", words)
        self.state.pop("last_reason", None)
        self._alert("normal", "missed_reason", f"{m.brand} missed — no clear reason given. Heard: \"{words}\"")
        self._say("unclear_saved")
        return self._next()

    def _same_reason_answer(self, text, r: NLUResult, confidence: float):
        cur = self.state["cur"]
        own = self._clear_reason(r, confidence)
        if own and not (r.intent == "yes" and own == "other"):          # they gave a reason of their own
            cur["step"] = "reason"
            return self._on_reason(text, r)
        if r.intent == "yes" and min(confidence, r.confidence) >= LOW_CONF:
            prev = self.state["last_reason"]
            same = NLUResult(intent="reason", reason=prev["reason"], confidence=1.0,
                             symptoms=[prev["symptom"]] if prev.get("symptom") else [], translation_en=prev.get("note_en"))
            return self._on_reason(prev["note"], same, repeat=True)
        if r.intent == "off_topic":
            self._note_extra(text, r, {"step": "unrelated"})
        cur["step"] = "reason"
        return self._ask()

    def _save_reason(self, m: Medicine, reason: str, note: str) -> None:
        ev = self._event(m.id, self.call.slot)
        if ev:
            ev.reason, ev.note = reason, note
        self.state["answers"].setdefault(str(m.id), {})["reason"] = reason

    def _on_reason(self, text, r: NLUResult, repeat: bool = False):
        m = self._med(self.state["cur"]["med"])
        reason = r.reason or "other"
        self._save_reason(m, reason, text)
        ans = self.state["answers"][str(m.id)]
        self.state["last_reason"] = {"reason": reason, "note": text, "note_en": r.translation_en}
        if reason == "refused":
            self._alert("high", "missed_reason",
                        f"{m.brand} missed — patient does not want to take it: \"{r.translation_en or text}\"")
            self._say("refused_ok")
            return self._next()
        if reason == "side_effect":
            sym = next((s for s in r.symptoms if s not in RED_FLAG_NAMES), None) or "side_effect"
            ans["symptom"] = sym
            self.state["last_reason"]["symptom"] = sym
            if not repeat:                  # "since when" was already asked for the first medicine
                s = self._symptom(sym, "side_effect", text, r.translation_en)
                self.state["symptom_id"] = s.id
                self.state["queue"].insert(0, {"step": "since", "med": m.id})
            self._alert("normal", "side_effect",
                        f"{m.brand} missed — reports {sym.replace('_', ' ')}: \"{r.translation_en or text}\"")
        elif reason == "ran_out":
            self._alert("high", "ran_out", f"{m.brand} has run out — dose missed. Please arrange a refill.")
            m.stock = 0  # they just told us: keep the dashboard forecast right
            self._say("ran_out_ok")
            return self._next()
        named = not repeat and f"ack_{reason}" in T.LINES["hi"]
        self._ack(r, fallback=f"ack_{reason}" if named else "noted")
        return self._next()

    def _on_since(self, text, r: NLUResult):
        sid = self.state.get("symptom_id")
        if sid:
            s = self.db.get(Symptom, sid)
            s.since = r.extra or r.translation_en or text
        return self._next()

    def _on_wellbeing_sleep(self, text, r):
        return self._wellbeing(text, r, "poor_sleep")

    def _on_wellbeing_appetite(self, text, r):
        return self._wellbeing(text, r, "low_appetite")

    def _wellbeing(self, text, r: NLUResult, default_name: str):
        other = [x for x in r.symptoms if x not in RED_FLAG_NAMES]
        if r.wellbeing_ok is not False and other:
            # "Theek, par aaj pet mein dard hai": fine overall, but a symptom is still worth noting
            self._symptom(other[0], "wellbeing", text, r.translation_en)
            self._ack(r, fallback="noted")
            return self._next()
        if r.wellbeing_ok is False:
            name = next((s for s in r.symptoms if s not in RED_FLAG_NAMES), None) or default_name
            self._symptom(name, "wellbeing", text, r.translation_en)
            if len(text.split()) <= VAGUE_WORDS:
                # "kharab thi": one gentle follow-up. A detailed answer is never asked again.
                self.state["queue"].insert(0, {"step": "wellbeing_followup", "med": None})
            self._ack(r, fallback=f"ack_{default_name}")
        return self._next()

    def _on_wellbeing_followup(self, text, r: NLUResult):
        if r.intent != "no":
            self._symptom(r.symptoms[0] if r.symptoms else "wellbeing_note", "wellbeing", text, r.translation_en)
        self._ack(r)
        return self._next()

    def _on_greeting_inbound(self, text, r: NLUResult):
        return self._concern(text, r)

    def _not_health(self) -> TurnOut:
        """Patient called about something unrelated to health: don't record or alert, gently steer back."""
        return self._emit("health_only")

    def _on_anything_else(self, text, r: NLUResult):
        if r.intent == "no":
            return self._end("concern_recorded", outcome="concern_recorded")
        return self._concern(text, r)

    def _concern(self, text, r: NLUResult):
        name = next((s for s in r.symptoms if s not in RED_FLAG_NAMES), None) or "concern"
        self._symptom(name, "concern", text, r.translation_en)
        self._alert("normal", "concern", f"Patient called Anvaya: \"{r.translation_en or text}\"")
        self.state["cur"] = {"step": "anything_else", "med": None}
        if self._ack(r, fallback=None):
            return self._emit("anything_else_q")   # her own acknowledgement replaces "Likh liya."
        return self._ask()

    # ------------------------------------------------------------------ cross-cutting
    def _silence(self) -> TurnOut:
        self.state["silence"] = self.state.get("silence", 0) + 1
        if self.state["silence"] == 1:
            self._say("are_you_there")
            return self._ask()
        t = self._end("bye_silence", outcome="no_response", status="missed")
        retries.schedule_retry(self.db, self.patient.id, self.call.slot, 15, attempt=self.call.attempt + 1)
        self.db.commit()
        return t

    def _low_confidence(self, text: str) -> TurnOut:
        cur = self.state["cur"]
        self.state["reask"] = self.state.get("reask", 0) + 1
        if self.state["reask"] == 1:
            if cur["step"] == "dose":
                return self._emit("ask_dose_simple", **self._pill(cur["med"]))
            if EXPECT.get(cur["step"]) == "yes_no":
                self._say("say_yes_no")
            else:
                self._say("reask")
            return self._ask()
        # second miss: never guess
        self.state["reask"] = 0
        if cur["step"] == "dose" and cur["med"]:
            m = self._med(cur["med"])
            self._save_dose(m, "unclear")
            self._alert("normal", "unclear", f"Couldn't understand the answer about {m.brand} — marked unclear. Heard: \"{text}\"")
            self._say("unclear_saved")
        if cur["step"] == "greeting":
            self.state["queue"] = self._build_queue()
        return self._next()

    def _red_flag(self, text: str, r: NLUResult) -> str | None:
        flags = [s for s in r.symptoms if s in RED_FLAG_NAMES]
        if flags:
            return flags[0]
        return kw.reading_out_of_limits(text, r.value, self.patient.limits or {})

    def _ask_flag(self, flag: str, text: str, r: NLUResult) -> TurnOut:
        """Check once before ending the call: a misheard or unusual phrase must not end it on its own."""
        note = Alert(patient_id=self.patient.id, call_id=self.call.id, priority="normal", type="concern", created_at=clock.now(),
                     message=f"Possible {RED_FLAG_EN.get(flag, flag)}: \"{r.translation_en or text}\". Anvaya is asking to confirm.")
        self.db.add(note)
        self.db.flush()
        cur = self.state["cur"]
        self.state["pending"] = {"flag": flag, "text": text, "said_en": r.translation_en}
        self.state["asked_from"], self.state["note_id"] = cur, note.id
        self.state["cur"] = {"step": "confirm_flag", "med": cur.get("med")}
        return self._ask()

    def _confirm_answer(self, text: str, r: NLUResult, confidence: float) -> TurnOut:
        said_no = r.intent in ("no", "not_taken") and min(confidence, r.confidence) >= LOW_CONF
        denied = not self._red_flag(text, r) and not kw.unsure_or_ongoing(text) and (said_no or bool(kw.negated_red_flags(text)))
        if not denied:   # yes, unclear, "don't know", "it hasn't stopped": treat it as real
            return self._red_flag_end(**self.state["pending"])
        flag = self.state["pending"]["flag"]
        note = self.db.get(Alert, self.state["note_id"])
        note.message = note.message.replace("Anvaya is asking to confirm.", "Asked to confirm, patient said no.")
        self.state["denied_flags"] = [*self.state.get("denied_flags", []), flag]
        self.state["cur"] = self.state["asked_from"]
        return self._ask()

    def _red_flag_end(self, flag: str, text: str, said_en: str | None) -> TurnOut:
        self._symptom(flag, "concern", text, said_en)
        cg = self.patient.caregivers[0] if self.patient.caregivers else None
        who = f"{cg.name} ({cg.relation})" if cg else "caregiver"
        self._alert("red", "red_flag",
                    f"RED FLAG: {RED_FLAG_EN.get(flag, flag)}. Patient said: \"{said_en or text}\""
                    + (f" ({text})" if said_en else "") + f". Anvaya told them to call 108 if worse; notifying {who}.")
        return self._end("red_flag", outcome="red_flag")

    def _apply_correction(self, med_id: int, status: str, slot: str | None):
        m = self._med(med_id)
        slot = slot if slot in (m.times or []) else (m.times or [self.call.slot])[0]
        prev = self._event(m.id, slot)
        if prev and prev.status == "taken" and status != "taken":
            m.stock += 1
        self._save_dose(m, status, slot=slot)
        self._say("correction_readback", **self._pill(m.id), status_word=T.STATUS_WORD[self.lang][status],
                  status_en=T.STATUS_WORD["en"][status])

    # ------------------------------------------------------------------ flow helpers
    def _build_queue(self) -> list[dict]:
        meds = self._due_meds()
        q = [{"step": "dose", "med": m.id} for m in meds]
        evening_only = not settings.wellbeing_every_call and self.call.slot == "evening" and any("morning" in (m.times or []) for m in self._active_meds())
        if not self.state.get("recheck") and not evening_only:    # once a day, unless the demo switch is on
            q += [{"step": "wellbeing_sleep", "med": None}, {"step": "wellbeing_appetite", "med": None}]
        return q  # no end-of-call read-back: corrections are taken any time during the call

    def _due_meds(self) -> list[Medicine]:
        recheck = (self.call.state or {}).get("recheck_meds")
        if recheck:
            self.state["recheck"] = True
            return [m for m in self._active_meds() if m.id in recheck]
        return [m for m in self._active_meds() if self.call.slot in (m.times or [])]

    def _active_meds(self) -> list[Medicine]:
        return sorted([m for m in self.patient.medicines if m.active], key=lambda m: m.id)

    def _next(self) -> TurnOut:
        q = self.state["queue"]
        if not q:
            return self._close()
        nxt = q.pop(0)
        self.state["cur"] = nxt
        self.state["reask"] = 0
        return self._ask()

    def _alert_low_stock(self) -> None:
        """Refill alert from the tracked pill count; the patient is never asked. One open alert per medicine."""
        open_alerts = self.db.query(Alert).filter(Alert.patient_id == self.patient.id, Alert.acknowledged_at.is_(None),
                                                  Alert.type.in_(("low_stock", "ran_out"))).all()
        for m in self._due_meds():
            f = stock.forecast(m)
            if not f["low"] or any(a.message.startswith((f"{m.brand}:", f"{m.brand} has run out")) for a in open_alerts):
                continue
            self._alert("high", "low_stock",
                        f"{m.brand}: {m.stock} tablets left (~{f['days_left']} days). Please arrange a refill.")

    def _close(self) -> TurnOut:
        key = "close_next_plain" if self._had_problem() else "close_next"   # no "very good" after bad news
        self._alert_low_stock()
        nxt = "evening" if self.call.slot == "morning" else "morning"
        hhmm = (self.patient.call_times or {}).get(nxt, "08:00" if nxt == "morning" else "20:00")
        words, words_en = T.close_time_words(self.lang, nxt, hhmm)
        return self._end(key, outcome="completed", next_time=words, next_time_en=words_en)

    def _had_problem(self) -> bool:
        """Did this call turn up anything wrong: a missed or unclear medicine, a symptom, a concern?"""
        mine = {"call_id": self.call.id}
        return bool(self.db.query(Symptom).filter_by(**mine).first() or self.db.query(Alert).filter_by(**mine).first()
                    or self.db.query(DoseEvent).filter_by(**mine).filter(DoseEvent.status != "taken").first())

    def _ask(self) -> TurnOut:
        cur = self.state["cur"]
        step, med = cur["step"], (self._med(cur["med"]) if cur.get("med") else None)
        p = self.patient
        if step == "confirm_flag":
            flag = self.state["pending"]["flag"]
            word = T.SYMPTOM_WORD[self.lang].get(flag, T.SYMPTOM_WORD[self.lang]["_"])
            return self._emit("confirm_flag", symptom_word=word[:1].upper() + word[1:],
                              symptom_en=T.SYMPTOM_WORD["en"].get(flag, flag).capitalize())
        if step == "greeting":
            slot = self.call.slot or "morning"
            return self._emit("greeting_outbound", honorific=p.honorific, slot_word=T.SLOT_WORD[self.lang][slot], slot_en=slot)
        if step == "greeting_inbound":
            return self._emit("greeting_inbound", honorific=p.honorific)
        if step == "dose":
            return self._emit("ask_dose", brand=med.brand, look=med.look(self.lang), look_en=med.look_en)
        if step == "reason_same":
            return self._emit("ask_reason_same", **self._pill(med.id))
        if step == "reason" and cur.get("followup"):
            return self._emit(cur["followup"], **self._pill(med.id))
        key = {"reason": "ask_reason", "since": "ask_since", "wellbeing_sleep": "ask_sleep",
               "wellbeing_appetite": "ask_appetite", "wellbeing_followup": "wellbeing_followup",
               "anything_else": "anything_else"}[step]
        return self._emit(key)

    def _ack(self, r: NLUResult, fallback: str | None = "noted") -> bool:
        """Say the LLM's reflective acknowledgement if it passes the safety guard, else a fixed line."""
        text = safe_ack(r.ack, self.lang, [m.brand for m in self.patient.medicines])
        if text:
            self._prefix.append((text, r.ack_en or r.translation_en or text))
            return True
        if fallback:
            self._say(fallback)
        return False

    TELLS_FAMILY = {"extra_noted", "unclear_saved", "ran_out_ok", "refused_ok"}

    def _say(self, key: str, **kw_):
        if key in self.TELLS_FAMILY:
            if any("bata dungi" in p[0] or "sangte" in p[0] or "சொல்லிடுறேன்" in p[0] or "let your" in p[0]
                   for p in self._prefix):
                return  # already told them we'll inform the family in this reply
        self._prefix.append(T.line(self.lang, key, **self._common(), **kw_))

    def _emit(self, key: str, ended: bool = False, **kw_) -> TurnOut:
        text, en = T.line(self.lang, key, **self._common(), **kw_)
        parts = self._prefix + [(text, en)]
        self._prefix = []
        line, line_en = " ".join(p[0] for p in parts), " ".join(p[1] for p in parts)
        self._log("anvaya", line, line_en)
        self.call.state = copy.deepcopy(self.state)
        flag_modified(self.call, "state")
        self.db.commit()
        return TurnOut(call_id=self.call.id, line=line, line_en=line_en, step=self.state["cur"]["step"],
                       listen=not ended, ended=ended, language=self.lang, outcome=self.call.outcome,
                       pause_ms=PAUSE_MS.get(self.state["cur"]["step"], 1500))

    def _end(self, key: str, outcome: str, status: str = "completed", **kw_) -> TurnOut:
        self.call.outcome, self.call.status, self.call.ended_at = outcome, status, clock.now()
        self.state["cur"] = {"step": "end", "med": None}
        return self._emit(key, ended=True, **kw_)

    def _common(self) -> dict:
        cg = self.patient.caregivers[0] if self.patient.caregivers else None
        rel = cg.relation if cg and cg.relation in ("son", "daughter") else "other"
        return {"relation_word": T.RELATION_WORD[self.lang][rel], "relation_en": T.RELATION_WORD["en"][rel]}

    # ------------------------------------------------------------------ persistence
    def _ctx(self, cur: dict) -> NLUContext:
        meds = [MedInfo(id=m.id, brand=m.brand, generic=m.generic, purpose=m.purpose, look=m.look(self.lang),
                        aliases=m.aliases or []) for m in self._active_meds()]
        question = next((t["text"] for t in reversed(self.call.transcript or []) if t["speaker"] == "anvaya"), "")
        return NLUContext(language=self.lang, expect=EXPECT.get(cur["step"], "concern"), medicines=meds,
                          current_medicine_id=cur.get("med"), question=question)

    def _med(self, mid) -> Medicine:
        return self.db.get(Medicine, int(mid))

    def _event(self, med_id: int, slot: str | None) -> DoseEvent | None:
        return self.db.query(DoseEvent).filter_by(medicine_id=med_id, date=clock.now().date(), slot=slot).one_or_none()

    def _save_dose(self, m: Medicine, status: str, slot: str | None = None):
        slot = slot or self.call.slot or (m.times or ["morning"])[0]
        ev = self._event(m.id, slot)
        if ev is None:
            ev = DoseEvent(patient_id=m.patient_id, medicine_id=m.id, date=clock.now().date(), slot=slot, status=status)
            self.db.add(ev)
        prev = ev.status if ev.id else None
        ev.status, ev.call_id = status, self.call.id
        if status == "taken" and prev != "taken":
            stock.decrement(self.db, m)
        if status == "taken":
            ev.reason = None
        if slot == self.call.slot:
            a = self.state["answers"].setdefault(str(m.id), {})
            a["status"] = status
            if status == "taken":
                a.pop("reason", None)
                a.pop("symptom", None)
        self.db.flush()

    def _symptom(self, name, kind, quote, quote_en) -> Symptom:
        s = Symptom(patient_id=self.patient.id, call_id=self.call.id, name=name, kind=kind, quote=quote,
                    quote_en=quote_en if quote_en else (quote if self.lang == "en" else None), created_at=clock.now())
        self.db.add(s)
        self.db.flush()
        return s

    def _alert(self, priority, type_, message):
        self.db.add(Alert(patient_id=self.patient.id, call_id=self.call.id, priority=priority, type=type_,
                          message=message, created_at=clock.now()))
        self.db.flush()

    def _log(self, speaker, text, text_en=None, provider=None):
        tr = list(self.call.transcript or [])
        tr.append({"speaker": speaker, "text": text, "text_en": text_en, "ts": clock.now().isoformat(), "provider": provider})
        self.call.transcript = tr
        flag_modified(self.call, "transcript")


@sa_event.listens_for(Session, "before_flush")
def _alert_if_dropped_while_confirming(session, *_):
    """The call closed (hung up, line lost, tab closed) before the patient answered "is it happening now?"."""
    for c in list(session.dirty):
        if not (isinstance(c, Call) and c.status in ("completed", "missed")
                and ((c.state or {}).get("cur") or {}).get("step") == "confirm_flag"):
            continue
        p = c.state["pending"]
        c.state = {**c.state, "cur": {"step": "end", "med": None}}   # raise it once
        c.outcome = "red_flag"
        said = p["said_en"] or p["text"]
        session.add(Symptom(patient_id=c.patient_id, call_id=c.id, name=p["flag"], kind="concern", quote=p["text"],
                            quote_en=p["said_en"], created_at=clock.now()))
        session.add(Alert(patient_id=c.patient_id, call_id=c.id, priority="red", type="red_flag", created_at=clock.now(),
                          message=f"RED FLAG: {RED_FLAG_EN.get(p['flag'], p['flag'])}. Patient said: \"{said}\". "
                                  "The call ended before confirming."))
