"""Deterministic call script. The engine decides every question; NLU only reads answers.

State (call.state):
  cur: {"step": str, "med": int|None}     current question
  queue: [{"step", "med"}]                 questions still to ask
  reask: int, silence: int
  answers: {med_id: {"status", "reason", "symptom"}}
  pending_number: int|None, symptom_id: int|None
"""
import copy
from datetime import timedelta

from sqlalchemy.orm.attributes import flag_modified

from app import clock
from app.engine.ack import safe_ack
from app.engine import keywords as kw
from app.engine import nlu
from app.engine import templates as T
from app.models import Alert, Call, DoseEvent, Medicine, Patient, StockCheck, Symptom
from app.schemas import MedInfo, NLUContext, NLUResult, TurnOut
from app.services import retries, stock

LOW_CONF = 0.6
RED_FLAG_NAMES = set(kw.RED_FLAGS)
EXPECT = {"greeting": "yes_no", "dose": "dose", "reason": "reason", "since": "since",
          "wellbeing_sleep": "wellbeing", "wellbeing_appetite": "wellbeing", "wellbeing_followup": "concern",
          "stock": "number", "stock_confirm": "confirm",
          "greeting_inbound": "concern", "anything_else": "concern", "symptom_followup": "followup"}
VAGUE_WORDS = 4  # a bad sleep/appetite answer this short ("kharab thi") gets one follow-up question
# Steps whose answer is free text about how they feel: a remark there is the answer, not a side note.
FREE_TEXT_STEPS = {"reason", "since", "wellbeing_sleep", "wellbeing_appetite", "wellbeing_followup",
                   "greeting_inbound", "anything_else", "symptom_followup"}
FOLLOWUP_DAYS = 3  # a problem reported within this many days gets "Ab kaisa hai?" on the next call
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
        self.state.update(cur=first, queue=[], reask=0, silence=0, answers={}, pending_number=None, symptom_id=None)
        if c.direction == "inbound":
            # She called, but every call is for her medicines first: today's unanswered doses, then the follow-ups,
            # then whatever she wanted to tell us. (Nothing due, or all answered: straight to "Boliye, kya baat hai?")
            q = self._build_queue(unanswered_only=True)
            if any(x["step"] == "dose" for x in q):
                self.state["queue"] = q + [{"step": "anything_else", "med": None}]
                self._say("greeting_inbound_meds", honorific=self.patient.honorific)
                return self._next()
        return self._ask()

    def handle(self, text: str | None, event: str = "speech", confidence: float = 1.0,
               understood: NLUResult | None = None) -> TurnOut:
        """`understood`: the answer already read by a model that heard the audio itself (Gemini Live). The caller
        must have passed it through nlu.check (medicine ids, the fixed red-flag rule on every transcript it has);
        it is used as is, not classified again."""
        text = (text or "").strip()
        if event == "silence":
            return self._silence()
        if event == "noisy":
            self._say("noisy")
            return self._ask()
        self.state["silence"] = 0
        cur = self.state["cur"]
        r = understood if understood is not None else nlu.classify(text, self._ctx(cur))
        self._log("patient", text, r.translation_en)

        flag = self._red_flag(text, r)
        if flag:
            return self._red_flag_end(flag, text, r)
        if r.intent == "correction" and r.medicine_id and r.status:
            self._apply_correction(r.medicine_id, r.status, kw.detect_slot(text) or self.call.slot)
            return self._ask()
        self._note_extra(text, r, cur)
        if r.intent == "off_topic" and cur["step"] in ("greeting_inbound", "anything_else"):
            if r.extra_topic != "medicine":
                return self._not_health()
            r.intent = "concern"   # talk about her medicines is never "not health": the handler starts the check-in
        if r.intent == "off_topic":   # unrelated answer: ask once more, then move on (never taken as "fine")
            if self.state.get("reask", 0) >= 1:   # second time off track: move on, never loop
                return self._low_confidence(text)
            self.state["reask"] = 1
            if cur["step"] == "dose":            # ask the unanswered question once more, simply
                return self._emit("ask_dose_simple", **self._pill(cur["med"]))
            return self._ask()
        if cur["step"] == "stock" and r.intent == "dont_know":
            return self._stock_unknown()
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
        if status in ("missed", "partial") and r.reason and r.reason != "other":
            # "Nahi li, khatam ho gayi thi": the reason is already said — don't ask "Kyun reh gayi?"
            self.state["cur"] = {"step": "reason", "med": m.id}
            return self._on_reason(text, r)
        if status in ("missed", "partial"):
            self.state["queue"].insert(0, {"step": "reason", "med": m.id})
        elif status == "pending":
            retries.schedule_recheck(self.db, self.call, [m.id])
            self._say("pending_ok")
        return self._next()

    def _on_reason(self, text, r: NLUResult):
        m = self._med(self.state["cur"]["med"])
        reason = r.reason or "other"
        ev = self._event(m.id, self.call.slot)
        if ev:
            ev.reason, ev.note = reason, text
        ans = self.state["answers"].setdefault(str(m.id), {})
        ans["reason"] = reason
        if reason == "side_effect":
            sym = next((s for s in r.symptoms if s not in RED_FLAG_NAMES), None) or "side_effect"
            ans["symptom"] = sym
            s = self._symptom(sym, "side_effect", text, r.translation_en)
            self.state["symptom_id"] = s.id
            self.state["queue"].insert(0, {"step": "since", "med": m.id})
            self._alert("normal", "side_effect",
                        f"{m.brand} missed — reports {sym.replace('_', ' ')}: \"{r.translation_en or text}\"")
        elif reason == "ran_out":
            self._alert("high", "ran_out", f"{m.brand} has run out — dose missed. Please arrange a refill.")
            m.stock = 0  # they just told us: no pill-count question for it later in this call
            self.state["queue"] = [q for q in self.state["queue"] if not (q["step"] == "stock" and q["med"] == m.id)]
            self._say("ran_out_ok")
            return self._next()
        self._ack(r, fallback=f"ack_{reason}" if f"ack_{reason}" in T.LINES["hi"] else "noted")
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

    def _on_stock(self, text, r: NLUResult):
        if r.value is None:
            return self._low_confidence(text)
        self.state["pending_number"] = int(r.value)
        self.state["cur"] = {"step": "stock_confirm", "med": self.state["cur"]["med"]}
        return self._ask()

    def _on_stock_confirm(self, text, r: NLUResult):
        med_id = self.state["cur"]["med"]
        if r.intent == "number" and r.value is not None:
            self.state["pending_number"] = int(r.value)
            return self._ask()
        if r.intent == "no":
            self.state["cur"] = {"step": "stock", "med": med_id}
            return self._ask()
        m = self._med(med_id)
        expected, reported = m.stock, self.state["pending_number"]
        # Cross-check the self-report: the count we expect follows the doses they said they took.
        # Only the family hears about a mismatch; Anvaya never questions the patient about it.
        self.db.add(StockCheck(patient_id=m.patient_id, medicine_id=m.id, call_id=self.call.id,
                               expected=expected, reported=reported, created_at=clock.now()))
        mismatch = stock.count_mismatch(expected, reported)
        if mismatch:
            self._alert("normal", "pill_count", stock.mismatch_message(m.brand, expected, reported, mismatch))
        m.stock = reported
        f = stock.forecast(m)
        self._alert("high" if f["low"] else "normal", "low_stock",
                    f"{m.brand}: {m.stock} tablets left (~{f['days_left']} days). Please arrange a refill.")
        return self._next()

    def _stock_unknown(self) -> TurnOut:
        """'Pata nahi' is a real answer for a pill count: tell the family, don't re-ask."""
        m = self._med(self.state["cur"]["med"])
        self._alert("high", "low_stock", f"{m.brand} is running low and the patient doesn't know how many are left. "
                                         f"Please check and arrange a refill.")
        self._say("unclear_saved")
        return self._next()

    def _on_greeting_inbound(self, text, r: NLUResult):
        return self._concern(text, r)

    def _not_health(self) -> TurnOut:
        """Patient called about something unrelated to health: don't record or alert, gently steer back."""
        return self._emit("health_only")

    def _on_anything_else(self, text, r: NLUResult):
        if r.intent == "no":
            return self._close()
        return self._concern(text, r)

    # --- follow-up on a problem she reported in the last few days ----------------------------------
    def _followup_step(self) -> dict | None:
        since = clock.now() - timedelta(days=FOLLOWUP_DAYS)
        s = (self.db.query(Symptom)
             .filter(Symptom.patient_id == self.patient.id, Symptom.created_at >= since,
                     Symptom.kind.in_(("side_effect", "concern")),
                     (Symptom.call_id.is_(None)) | (Symptom.call_id != self.call.id))
             .order_by(Symptom.created_at.desc()).first())
        return {"step": "symptom_followup", "med": None, "sym": s.id} if s else None

    def _on_symptom_followup(self, text, r: NLUResult):
        s = self.db.get(Symptom, self.state["cur"].get("sym"))
        other = [x for x in r.symptoms if x not in RED_FLAG_NAMES]
        if r.wellbeing_ok is True and not other:
            self._ack(r, fallback="ack_followup_better")
            return self._next()
        # same, worse, or not clearly better: count it again and tell the family
        name = s.name if s and s.name != "concern" else (other[0] if other else "concern")
        self._symptom(name, s.kind if s else "concern", text, r.translation_en)
        when = f" (first reported {s.created_at:%d %b})" if s else ""
        self._alert("normal", "concern", f"Follow-up: {name.replace('_', ' ')}{when} is not better. "
                                         f"Patient said: \"{r.translation_en or text}\"")
        self._say("ack_followup_same")
        return self._next()

    def _concern(self, text, r: NLUResult):
        name = next((s for s in r.symptoms if s not in RED_FLAG_NAMES), None) or "concern"
        self._symptom(name, "concern", text, r.translation_en)
        self._alert("normal", "concern", f"Patient called Anvaya: \"{r.translation_en or text}\"")
        self.state["concerns"] = self.state.get("concerns", 0) + 1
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
            if EXPECT.get(cur["step"]) in ("yes_no", "confirm"):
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

    def _red_flag_end(self, flag: str, text: str, r: NLUResult) -> TurnOut:
        self._symptom(flag, "concern", text, r.translation_en)
        cg = self.patient.caregivers[0] if self.patient.caregivers else None
        who = f"{cg.name} ({cg.relation})" if cg else "caregiver"
        self._alert("red", "red_flag",
                    f"RED FLAG: {RED_FLAG_EN.get(flag, flag)}. Patient said: \"{r.translation_en or text}\""
                    + (f" ({text})" if r.translation_en else "") + f". Anvaya told them to call 108 if worse; notifying {who}.")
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
    def _build_queue(self, unanswered_only: bool = False) -> list[dict]:
        meds = self._due_meds()
        if unanswered_only:  # a call she started: skip doses she already answered today
            meds = [m for m in meds if not ((ev := self._event(m.id, self.call.slot)) and ev.status in ("taken", "missed", "partial"))]
        q = [{"step": "dose", "med": m.id} for m in meds]
        if not self.state.get("recheck"):
            fu = self._followup_step()
            if fu:
                q.append(fu)
            q += [{"step": "wellbeing_sleep", "med": None}, {"step": "wellbeing_appetite", "med": None}]
            # only medicines this call is about — asking about a morning pill in the evening confuses people
            q += [{"step": "stock", "med": m.id} for m in meds if stock.days_left(m) < stock.LOW_DAYS]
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

    def _close(self) -> TurnOut:
        if self.call.direction == "inbound" and self.state.get("concerns"):
            return self._end("concern_recorded", outcome="concern_recorded")  # "...sab aapke beta ko bata dungi"
        nxt = "evening" if self.call.slot == "morning" else "morning"
        hhmm = (self.patient.call_times or {}).get(nxt, "08:00" if nxt == "morning" else "20:00")
        words, words_en = T.close_time_words(self.lang, nxt, hhmm)
        return self._end("close_next", outcome="completed", next_time=words, next_time_en=words_en)

    def _ask(self) -> TurnOut:
        cur = self.state["cur"]
        step, med = cur["step"], (self._med(cur["med"]) if cur.get("med") else None)
        p = self.patient
        if step == "greeting":
            slot = self.call.slot or "morning"
            return self._emit("greeting_outbound", honorific=p.honorific, slot_word=T.SLOT_WORD[self.lang][slot], slot_en=slot)
        if step == "greeting_inbound":
            return self._emit("greeting_inbound", honorific=p.honorific)
        if step == "dose":
            return self._emit("ask_dose", brand=med.brand, look=med.look(self.lang), look_en=med.look_en)
        if step == "stock":
            return self._emit("ask_stock", brand=med.brand, look=med.look(self.lang), look_en=med.look_en)
        if step == "symptom_followup":
            s = self.db.get(Symptom, cur.get("sym"))
            days = (clock.now().date() - s.created_at.date()).days if s else 3
            return self._emit("followup_ask", **T.followup_words(self.lang, s.name if s else "", days))
        if step == "anything_else" and not self.state.get("concerns"):
            return self._emit("anything_else_q")   # end of the check-in: "Aur kuch batana hai?"
        if step == "stock_confirm":
            n = self.state["pending_number"]
            return self._emit("confirm_number", number_words=kw.number_words(n, self.lang), number=n)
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

    TELLS_FAMILY = {"extra_noted", "unclear_saved", "ran_out_ok"}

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
                       listen=not ended, ended=ended, language=self.lang, outcome=self.call.outcome)

    def _end(self, key: str, outcome: str, status: str = "completed", **kw_) -> TurnOut:
        self.call.outcome, self.call.status, self.call.ended_at = outcome, status, clock.now()
        self.state["cur"] = {"step": "end", "med": None}
        return self._emit(key, ended=True, **kw_)

    def _common(self) -> dict:
        cg = self.patient.caregivers[0] if self.patient.caregivers else None
        rel = cg.relation if cg and cg.relation in ("son", "daughter") else "other"
        return {"relation_word": T.RELATION_WORD[self.lang][rel], "relation_en": T.RELATION_WORD["en"][rel]}

    def context(self) -> NLUContext:
        """What the current question expects: given to a model that listens for us (Gemini Live)."""
        return self._ctx(self.state.get("cur") or {"step": "greeting", "med": None})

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
