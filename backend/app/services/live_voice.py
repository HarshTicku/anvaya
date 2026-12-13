"""Voice to voice with Gemini Live, for the browser phone.

    browser mic (PCM 16 kHz) ──WS──▶ this bridge ──▶ Gemini Live (gemini-4-live)
    browser speaker (PCM 24 kHz) ◀──WS── this bridge ◀── Gemini's voice

Gemini hears the patient's audio itself and calls `submit_turn` with what she said (the engine's NLU fields).
LiveCall hands that to the same CallEngine every other channel uses, which records it and picks the next line.
Gemini then speaks that line word for word. So the engine still decides every line, the fixed red-flag rule still
runs on her words, and "unsure" still means re-ask once, then "unclear" (CLAUDE.md rules 1 to 4).

LiveCall is the database side (plain functions, tested without a network); Bridge is the async relay.
"""
import asyncio
import json
import logging
import time
from dataclasses import dataclass

from pydantic import ValidationError
from rapidfuzz import fuzz

from app import clock
from app.config import settings
from app.db import SessionLocal
from app.engine import keywords as kw
from app.engine import live_prompt, nlu
from app.engine import templates as T
from app.engine.call_engine import CallEngine
from app.models import Call, Patient
from app.schemas import NLUContext, NLUResult
from app.services import translate_later

log = logging.getLogger("anvaya.live")

PROVIDER = "gemini-live"
MAX_REPEATS = 2          # "phir se boliye" this many times per question; after that it counts as not understood
END_GRACE_S = 12.0       # the goodbye line should be spoken by then; end the call anyway
session_factory = SessionLocal  # injectable for tests


def available() -> bool:
    """Voice to voice only when its own key is set; otherwise the default STT -> LLM -> TTS pipeline."""
    return bool((settings.gemini_live_api_key or "").strip())


@dataclass
class Spoken:
    line: str
    line_en: str = ""
    ended: bool = False
    ctx: NLUContext | None = None     # what her next answer should be (None once the call has ended)
    patient_text: str | None = None
    speaker: str = "patient"
    delivery: str = ""                # how to say it (a repeat: slower, a little louder)
    wait: bool = False                # she asked for a minute: wait longer before "Hello?"


def today_snapshot(db, p: Patient, meds: list) -> str:
    """Her day so far, so Gemini understands "wahi chakkar" or "dawa le li" in context. Facts only."""
    from datetime import timedelta
    from app.models import Symptom
    from app.services import stock, today
    doses = today.today_status(db, p.id)
    lines = [f"    - {d['brand']} ({d['slot']}): {'not answered yet' if d['status'] == 'pending' else d['status']}"
             + (f", reason {d['reason']}" if d.get("reason") else "") for d in doses]
    low = [f"{m.brand} (~{int(stock.days_left(m))} days left)" for m in meds if stock.days_left(m) < stock.LOW_DAYS]
    since = clock.now() - timedelta(days=7)
    recent = (db.query(Symptom).filter(Symptom.patient_id == p.id, Symptom.created_at >= since)
              .order_by(Symptom.created_at.desc()).limit(6).all())
    syms = [f"{s.name.replace('_', ' ')}" + (f' ("{s.quote}")' if s.quote else "") for s in recent]
    return ("  Today so far (" + clock.now().strftime("%A %d %b, %H:%M") + "):\n" + ("\n".join(lines) or "    - no doses due today")
            + ("\n  Running low: " + ", ".join(low) if low else "")
            + ("\n  Said in the last 7 days: " + "; ".join(dict.fromkeys(syms)) if syms else "") + "\n")


def to_result(args: dict) -> NLUResult:
    """Tool arguments -> NLUResult. Anything malformed is "unclear" (never a guess)."""
    fields = set(NLUResult.model_fields)
    data = {k: v for k, v in (args or {}).items() if k in fields and v not in (None, "")}
    if "medicine_id" in data:
        try:
            data["medicine_id"] = int(data["medicine_id"])
        except (TypeError, ValueError):
            data.pop("medicine_id")
    data.setdefault("confidence", 0.0)
    try:
        return NLUResult.model_validate(data)
    except ValidationError as e:
        log.warning("live: malformed submit_turn %s: %s", args, str(e)[:200])
        return NLUResult(intent="unclear", confidence=0.0)


class LiveCall:
    """One call's engine side. Every method opens its own DB session (they run in worker threads)."""

    def __init__(self, call_id: int, lang: str = "hi"):
        self.call_id = call_id
        self.lang = lang
        self._step = None
        self.repeats = 0
        self.bad_audio = 0

    # ---------------------------------------------------------------- start / end
    @classmethod
    def begin(cls, patient_id: int | None = None, call_id: int | None = None,
              direction: str = "inbound", slot: str | None = None) -> tuple["LiveCall", Spoken, dict]:
        """Start a new call (patient_id: she pressed "Call Anvaya") or accept a ringing one (call_id)."""
        with session_factory() as db:
            if call_id is not None:
                call = db.get(Call, call_id)
                if not call:
                    raise LookupError("call not found")
            else:
                if not db.get(Patient, patient_id):
                    raise LookupError("patient not found")
                from app.routers.calls import default_slot
                call = Call(patient_id=patient_id, direction=direction, slot=slot or default_slot(), status="ringing",
                            attempt=1, state={}, transcript=[], scheduled_at=clock.now())
                db.add(call)
                db.commit()
            lc = cls(call.id, db.get(Patient, call.patient_id).language)
            if call.status == "ringing":
                for other in db.query(Call).filter(Call.patient_id == call.patient_id, Call.status == "ringing",
                                                   Call.id != call.id):
                    other.status, other.outcome, other.ended_at = "completed", "superseded", clock.now()
                db.commit()
                eng = CallEngine(db, call)
                t = eng.start()
                first = Spoken(t.line, t.line_en, t.ended, None if t.ended else eng.context())
            elif call.status == "in_progress":  # the page reconnected: say the last question again
                eng = CallEngine(db, call)
                last = next((x for x in reversed(call.transcript or []) if x["speaker"] == "anvaya"), None)
                first = Spoken(last["text"] if last else "", (last or {}).get("text_en") or "", False, eng.context())
            else:
                raise LookupError("call already ended")
            p = db.get(Patient, call.patient_id)
            cg = p.caregivers[0] if p.caregivers else None
            meds = sorted([m for m in p.medicines if m.active], key=lambda m: m.id)
            prompt = live_prompt.system_instruction(p, meds, p.honorific,
                                                    f"{cg.name} ({cg.relation})" if cg else "their family",
                                                    today=today_snapshot(db, p, meds), direction=call.direction,
                                                    slot=call.slot)
            lc._step = (call.state or {}).get("cur")
            info = {"call_id": call.id, "language": p.language, "patient": p.name, "system_instruction": prompt}
            return lc, first, info

    def hang_up(self) -> None:
        with session_factory() as db:
            c = db.get(Call, self.call_id)
            if c and c.status in ("in_progress", "ringing"):
                c.status, c.outcome, c.ended_at = "completed", c.outcome or "hung_up", clock.now()
                db.commit()

    # ---------------------------------------------------------------- turns
    def submit(self, args: dict, also_heard: str = "") -> Spoken:
        """Gemini reported what she said. Returns what Anvaya says next."""
        heard = (args or {}).get("heard") or "speech"
        text = ((args or {}).get("patient_said") or also_heard or "").strip()
        speaker = "someone_else" if (args or {}).get("speaker") == "someone_else" else "patient"
        with session_factory() as db:
            call = db.get(Call, self.call_id)
            if call is None or call.status != "in_progress":
                return Spoken("", ended=True)
            eng = CallEngine(db, call)
            self._new_question(call)

            if heard == "asked_repeat" and self.repeats < MAX_REPEATS:
                # she didn't hear or understand Anvaya: say the same line again; this is not a wrong answer
                self.repeats += 1
                self._log(db, call, "patient", text, (args or {}).get("translation_en"), speaker)
                last = self._last_anvaya(call)
                return Spoken(last[0], last[1], False, eng.context(), text, speaker,
                              delivery="She asked you to repeat. Say it again, slower and a little louder.")
            if heard == "asked_to_wait":
                self._log(db, call, "patient", text, (args or {}).get("translation_en"), speaker)
                line, en = T.line(eng.lang, "hold_on")
                self._log(db, call, "anvaya", line, en)
                return Spoken(line, en, False, eng.context(), text, speaker, wait=True)

            if heard in ("unclear_audio", "asked_repeat"):
                self.bad_audio += 1
                if heard == "unclear_audio" and self.bad_audio == 1:
                    t = eng.handle(text, event="noisy")          # "Aawaz saaf nahi aa rahi... phone paas rakhiye"
                else:                                            # still not understood: re-ask once, then "unclear"
                    r = nlu.check(text, NLUResult(intent="unclear", confidence=0.0), eng.context(), also_heard=also_heard)
                    t = eng.handle(text, understood=r)
            else:
                ctx = eng.context()
                r = nlu.check(text, to_result(args), ctx, also_heard=also_heard)
                t = eng.handle(text, understood=r)
            self._tag_patient_line(db, call, speaker)
            if text:
                translate_later.schedule(call.id)
            return Spoken(t.line, t.line_en, t.ended, None if t.ended else eng.context(), text, speaker)

    def silence(self) -> Spoken:
        with session_factory() as db:
            call = db.get(Call, self.call_id)
            if call is None or call.status != "in_progress":
                return Spoken("", ended=True)
            eng = CallEngine(db, call)
            t = eng.handle(None, event="silence")
            return Spoken(t.line, t.line_en, t.ended, None if t.ended else eng.context())

    # ---------------------------------------------------------------- helpers
    def _new_question(self, call: Call) -> None:
        step = (call.state or {}).get("cur")
        if step != self._step:
            self._step, self.repeats, self.bad_audio = step, 0, 0

    @staticmethod
    def _last_anvaya(call: Call) -> tuple[str, str]:
        last = next((x for x in reversed(call.transcript or []) if x["speaker"] == "anvaya"), None)
        return (last["text"], last.get("text_en") or "") if last else ("", "")

    @staticmethod
    def _log(db, call: Call, speaker: str, text: str, text_en: str | None = None, who: str = "patient") -> None:
        if not text:
            return
        from sqlalchemy.orm.attributes import flag_modified
        tr = list(call.transcript or [])
        tr.append({"speaker": speaker, "text": text, "text_en": text_en, "ts": clock.now().isoformat(),
                   "provider": PROVIDER + (" · someone else" if who == "someone_else" else "") if speaker == "patient" else None})
        call.transcript = tr
        flag_modified(call, "transcript")
        db.commit()

    @staticmethod
    def _tag_patient_line(db, call: Call, speaker: str) -> None:
        from sqlalchemy.orm.attributes import flag_modified
        tr = list(call.transcript or [])
        for x in reversed(tr):
            if x["speaker"] == "patient":
                x["provider"] = PROVIDER + (" · someone else" if speaker == "someone_else" else "")
                break
        call.transcript = tr
        flag_modified(call, "transcript")
        db.commit()


def drifted(spoken: str, expected: str) -> bool:
    """Did Gemini say something other than the engine's line? (Logged: it should never happen.)"""
    a, b = kw.norm(spoken or ""), kw.norm(expected or "")
    return bool(a and b) and fuzz.token_set_ratio(a, b) < 70


def connect_config(system_instruction: str):
    from google.genai import types
    decl = live_prompt.tool_declaration()
    behavior = types.Behavior[decl.pop("behavior")]
    start = (types.StartSensitivity.START_SENSITIVITY_HIGH if settings.live_start_sensitivity == "high"
             else types.StartSensitivity.START_SENSITIVITY_LOW)
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        system_instruction=system_instruction,
        temperature=0.3,  # it reads lines verbatim and fills a form: keep it steady
        tools=[types.Tool(function_declarations=[types.FunctionDeclaration(behavior=behavior, **decl)])],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=settings.gemini_live_voice))),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                start_of_speech_sensitivity=start,
                end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_LOW,  # don't cut off a slow speaker
                prefix_padding_ms=300,
                silence_duration_ms=settings.live_end_silence_ms),
            activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS),  # she can interrupt Anvaya
        context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()),
    )


class Bridge:
    """Relays one browser WebSocket and one Gemini Live session for the length of a call."""

    def __init__(self, ws, session, lc: LiveCall):
        self.ws, self.session, self.lc = ws, session, lc
        self.send_lock = asyncio.Lock()
        self.speaking = False
        self.busy = False                 # a tool call is being handled
        self.heard = ""                   # Gemini's transcript of her since the last tool call
        self.out = ""                     # Gemini's transcript of what it just said
        self.expected = ""
        self.deadline: float | None = None
        self.ending_at: float | None = None
        self.done = asyncio.Event()
        self._wait_s = settings.live_silence_s

    # ---------------------------------------------------------------- to the browser
    async def send_json(self, **m) -> None:
        async with self.send_lock:
            try:
                await self.ws.send_text(json.dumps(m, ensure_ascii=False))
            except Exception:  # noqa: BLE001 — the page went away; uplink notices and ends the call
                self.done.set()

    async def send_audio(self, b: bytes) -> None:
        async with self.send_lock:
            try:
                await self.ws.send_bytes(b)
            except Exception:  # noqa: BLE001
                self.done.set()

    async def show(self, sp: Spoken) -> None:
        if sp.patient_text:
            await self.send_json(type="line", speaker="patient", text=sp.patient_text, provider=PROVIDER,
                                 someone_else=sp.speaker == "someone_else")
        if sp.line:
            await self.send_json(type="line", speaker="anvaya", text=sp.line, text_en=sp.line_en, provider=PROVIDER)

    # ---------------------------------------------------------------- to Gemini
    async def say(self, sp: Spoken, note: str = "") -> None:
        """Make Gemini speak an engine line that is not a tool reply (start of call, silence check)."""
        from google.genai import types
        self.expected = sp.line
        await self.show(sp)
        if sp.ended:
            self.ending_at = time.monotonic() + END_GRACE_S
        if not sp.line:
            return
        await self.session.send_client_content(
            turns=types.Content(role="user", parts=[types.Part(text=live_prompt.speak(sp.line, sp.ctx, note))]),
            turn_complete=True)

    async def on_tool(self, fc) -> None:
        from google.genai import types
        if fc.name != live_prompt.TOOL_NAME:
            await self.session.send_tool_response(function_responses=[types.FunctionResponse(
                id=fc.id, name=fc.name, response={"error": "unknown tool; only submit_turn exists"})])
            return
        self.busy, self.deadline = True, None
        await self.send_json(type="state", mode="thinking")
        heard, self.heard = self.heard, ""
        try:
            sp = await asyncio.to_thread(self.lc.submit, dict(fc.args or {}), heard)
        except Exception:  # noqa: BLE001 — never leave her in silence: ask again
            log.exception("live: engine failed on %s", fc.args)
            sp = Spoken(*self._fallback_reask(), ctx=None)
        await self.show(sp)
        self.expected = sp.line
        reply = {"say": sp.line, "end_call": sp.ended,
                 "answer_guide": live_prompt.turn_guide(sp.ctx) if sp.ctx else "The call is over after this line."}
        if sp.delivery:
            reply["delivery"] = sp.delivery
        if not sp.line:
            reply["say"], reply["note"] = "", "Say nothing. Keep listening."
        await self.session.send_tool_response(function_responses=[types.FunctionResponse(
            id=fc.id, name=fc.name, response=reply)])
        self.busy = False
        if sp.ended:
            self.ending_at = time.monotonic() + END_GRACE_S
        self._wait_s = settings.live_wait_s if sp.wait else settings.live_silence_s

    def _fallback_reask(self) -> tuple[str, str]:
        return T.line(self.lc.lang, "reask")

    # ---------------------------------------------------------------- loops
    async def uplink(self) -> None:
        """Browser -> Gemini: her microphone, and the End-call button."""
        from google.genai import types
        from starlette.websockets import WebSocketDisconnect
        try:
            while not self.done.is_set():
                m = await self.ws.receive()
                if m.get("type") == "websocket.disconnect":
                    break
                if m.get("bytes"):
                    await self.session.send_realtime_input(
                        audio=types.Blob(data=m["bytes"], mime_type="audio/pcm;rate=16000"))
                elif m.get("text"):
                    msg = json.loads(m["text"])
                    if msg.get("type") == "hangup":
                        break
        except WebSocketDisconnect:
            pass
        finally:
            if not self.ending_at:
                await asyncio.to_thread(self.lc.hang_up)
            self.done.set()

    async def downlink(self) -> None:
        """Gemini -> browser: Anvaya's voice, captions, and her answers into the engine."""
        while not self.done.is_set():
            async for msg in self.session.receive():
                if msg.tool_call:
                    for fc in msg.tool_call.function_calls or []:
                        await self.on_tool(fc)
                sc = msg.server_content
                if sc is None:
                    if msg.go_away:
                        log.warning("live: Gemini will close the session in %s", msg.go_away.time_left)
                    continue
                if sc.input_transcription and sc.input_transcription.text:
                    self.heard += sc.input_transcription.text
                    if self.deadline:  # she is talking: not silence
                        self.deadline = time.monotonic() + settings.live_silence_s
                    await self.send_json(type="hearing", text=self.heard)
                if sc.model_turn:
                    for part in sc.model_turn.parts or []:
                        if part.inline_data and part.inline_data.data:
                            if not self.speaking:
                                self.speaking, self.deadline = True, None
                                await self.send_json(type="state", mode="speaking")
                            await self.send_audio(part.inline_data.data)
                if sc.output_transcription and sc.output_transcription.text:
                    self.out += sc.output_transcription.text
                if sc.interrupted:
                    self.speaking = False
                    await self.send_json(type="interrupted")
                if sc.turn_complete:
                    await self.turn_done()
                if self.done.is_set():
                    return

    async def turn_done(self) -> None:
        if self.out and self.expected and drifted(self.out, self.expected):
            log.warning("live: call %s said %r instead of %r", self.lc.call_id, self.out, self.expected)
        self.out, self.speaking = "", False
        if self.ending_at:
            await asyncio.sleep(0.6)  # let the last audio reach the speaker
            self.done.set()
            return
        if not self.busy:
            await self.send_json(type="state", mode="listening")
            self.deadline = time.monotonic() + self._wait_s

    async def watchdog(self) -> None:
        """Silence after a question goes to the engine ("Hello? Aawaz aa rahi hai?", then a goodbye and a retry)."""
        while not self.done.is_set():
            await asyncio.sleep(0.4)
            now = time.monotonic()
            if self.ending_at and now > self.ending_at:
                self.done.set()
                return
            if self.deadline and now > self.deadline and not (self.speaking or self.busy or self.heard.strip()):
                self.deadline, self._wait_s = None, settings.live_silence_s
                sp = await asyncio.to_thread(self.lc.silence)
                await self.say(sp, note="She has been silent. ")

    async def run(self, first: Spoken) -> None:
        await self.say(first)
        tasks = [asyncio.create_task(c) for c in (self.uplink(), self.downlink(), self.watchdog())]
        await self.done.wait()
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def serve(ws, *, patient_id: int | None, call_id: int | None, direction: str) -> None:
    """The /voice-live WebSocket: one call, start to finish."""
    from google import genai
    await ws.accept()
    if not available():
        await ws.send_text(json.dumps({"type": "error", "error": "voice_live_off"}))
        await ws.close()
        return
    try:
        lc, first, info = await asyncio.to_thread(LiveCall.begin, patient_id, call_id, direction)
    except LookupError as e:
        await ws.send_text(json.dumps({"type": "error", "error": str(e)}))
        await ws.close()
        return
    await ws.send_text(json.dumps({"type": "call", "call_id": info["call_id"], "language": info["language"]}))
    client = genai.Client(api_key=settings.gemini_live_api_key, http_options={"api_version": "v1beta"})
    bridge = None
    try:
        async with client.aio.live.connect(model=settings.gemini_live_model,
                                           config=connect_config(info["system_instruction"])) as session:
            bridge = Bridge(ws, session, lc)
            await bridge.run(first)
            await bridge.send_json(type="ended")
    except Exception as e:  # noqa: BLE001 — bad key, model not available, network: tell the page, end the call
        log.exception("live: session failed for call %s", info["call_id"])
        await asyncio.to_thread(lc.hang_up)
        try:
            await ws.send_text(json.dumps({"type": "error", "error": "gemini_live_failed", "detail": str(e)[:200]}))
        except Exception:  # noqa: BLE001
            pass
    finally:
        try:
            await ws.close()
        except Exception:  # noqa: BLE001
            pass
