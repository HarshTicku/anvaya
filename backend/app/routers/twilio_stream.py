"""WS /twilio/stream: Twilio Media Streams <-> listener <-> the shared turn pipeline (services/turns.py).

One PhoneSession per call. Everything runs on the event loop; every DB operation runs in a worker thread
with its own session. Audio from Twilio is 8 kHz mu-law, 20 ms per frame.
"""
import asyncio
import base64
import json
import logging
import random

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app import clock, locales
from app.config import settings
from app.db import SessionLocal
from app.engine.templates import ACKS
from app.models import Call
from app.providers import ProviderError, speech
from app.services import telephony, turns
from app.services.listener import BargeIn, Listener, Noisy, Resume, Silence, Utterance
from app.services.phone_audio import pcm16_8k_to_wav, ulaw_frames, ulaw_to_pcm16
from app.services.vad import SileroVAD

log = logging.getLogger("anvaya.phone")
router = APIRouter()

# Injectable for tests (no DB engine / ONNX model needed there).
session_factory = SessionLocal


def make_scorer():
    return SileroVAD().score  # one stateful VAD per call


END_MARK_TIMEOUT = 15.0


class PhoneSession:
    def __init__(self, ws: WebSocket):
        self.ws = ws
        self.listener: Listener | None = None
        # Audio Twilio sent before the greeting started playing (the patient's "Hello?" on pickup) queues up
        # while the greeting is prepared; heard late, it would barge in on the greeting's first syllable.
        self.listen_from_ms = 0.0
        self.call_id: int | None = None
        self.call_sid: str | None = None
        self.stream_sid: str | None = None
        self.lang = locales.DEFAULT
        self.closed = False
        self.line_n = 0
        self.cur_mark: str | None = None            # the line mark we are waiting for (listener "speaking")
        self.mark_events: dict[str, asyncio.Event] = {}
        self.speak_gen = 0                          # bumped by barge-in/close: aborts a running frame loop
        self.gen = 0                                # bumped by Resume: older turn results are discarded
        self.resumed = False
        self.prev_pcm = b""
        self.tasks: set[asyncio.Task] = set()
        self.last_turn_task: asyncio.Task | None = None   # newest turn task only (not acks)
        self.turn_futs: set[asyncio.Future] = set()       # run_turn worker threads still in flight
        self.ack_token: object | None = None              # identifies the ack that currently holds "speaking"
        self.ended = False

    # ---------- sending ----------
    async def send(self, obj: dict) -> bool:
        if self.closed:
            return False
        try:
            await self.ws.send_text(json.dumps(obj))
            return True
        except Exception:
            self.closed = True
            return False

    async def send_audio(self, ulaw: bytes) -> bool:
        gen = self.speak_gen
        for fr in ulaw_frames(ulaw):
            if gen != self.speak_gen or self.closed:
                return False
            if not await self.send({"event": "media", "streamSid": self.stream_sid,
                                    "media": {"payload": base64.b64encode(fr).decode()}}):
                return False
        return gen == self.speak_gen

    async def speak(self, audio_b64: str | None) -> str | None:
        """Send a line, then a mark; the listener counts as speaking until that mark returns."""
        if not audio_b64:
            return None
        self.line_n += 1
        self.ack_token = None  # a real line takes over "speaking" from any ack
        name = f"line-{self.line_n}"
        self.mark_events[name] = asyncio.Event()
        self.cur_mark = name
        self.listener.set_speaking(True)
        if not await self.send_audio(base64.b64decode(audio_b64)):
            if self.cur_mark == name:  # aborted by barge-in / close
                self.cur_mark = None
            return None
        await self.send({"event": "mark", "streamSid": self.stream_sid, "mark": {"name": name}})
        return name

    async def play_ack(self, gen: int) -> None:
        line = random.choice(ACKS.get(self.lang) or ACKS["en"])
        try:
            b64, _ = await asyncio.to_thread(speech.tts, line, self.lang, "ulaw8k")
        except Exception:
            log.exception("ack tts failed")
            return
        if not b64 or self.closed or gen != self.gen or not self.listener.preparing:
            return  # the reply is already out (or the patient carried on): an ack now would be noise
        ulaw = base64.b64decode(b64)
        token = object()
        # While the ack plays, use the echo-hardened thresholds so its own echo is not heard as the patient.
        if self.cur_mark is None and not self.listener.in_seg:
            self.ack_token = token
            self.listener.set_speaking(True)
        try:
            await self.send_audio(ulaw)  # no mark: tracked by a timer instead
            if self.ack_token is token:
                await asyncio.sleep(len(ulaw) / 8000 + 0.3)
        finally:
            # only release if a real reply / barge-in has not taken over "speaking" meanwhile
            if self.ack_token is token:
                self.ack_token = None
                if self.cur_mark is None and self.listener is not None:
                    self.listener.set_speaking(False)

    # ---------- DB in worker threads ----------
    def _db_start(self, call_id: int):
        with session_factory() as db:
            call = db.get(Call, call_id)
            if call is None or call.status not in ("ringing", "in_progress"):
                return None
            if call.twilio_sid and call.twilio_sid != self.call_sid:
                log.warning("stream start for call %s with a foreign callSid: refused", call_id)
                return None  # someone else's stream: never rebind an already-bound call
            call.channel, call.twilio_sid = "phone", self.call_sid
            call.status, call.started_at = "in_progress", call.started_at or clock.now()
            db.commit()
            return turns.start_call_turn(db, call, tts_format="ulaw8k")

    def _db_turn(self, **kw):
        with session_factory() as db:
            call = db.get(Call, self.call_id)
            try:
                return turns.run_turn(db, call, tts_format="ulaw8k", **kw)
            except ProviderError as e:  # STT outage: same as an unclear answer
                log.warning("phone turn: provider error (%s), treating as noisy", e)
                return turns.run_turn(db, call, event="noisy", tts_format="ulaw8k")

    def _db_hung_up(self) -> None:
        with session_factory() as db:
            call = db.get(Call, self.call_id)
            if call is not None and call.status == "in_progress":
                call.status, call.outcome, call.ended_at = "completed", "hung_up", clock.now()
                db.commit()

    # ---------- turns ----------
    def spawn(self, coro, turn: bool = False) -> asyncio.Task:
        t = asyncio.create_task(coro)
        self.tasks.add(t)
        if turn:
            self.last_turn_task = t
        t.add_done_callback(self.tasks.discard)
        return t

    async def turn_task(self, gen: int, prev: asyncio.Task | None = None, **kw) -> None:
        try:
            if prev is not None:
                try:
                    await asyncio.shield(prev)  # the first half must be finished before it is undone
                except Exception:
                    pass
            fut = asyncio.ensure_future(asyncio.to_thread(self._db_turn, **kw))
            self.turn_futs.add(fut)
            fut.add_done_callback(self._turn_fut_done)
            try:
                turn = await asyncio.shield(fut)  # cancelling this task leaves the thread future for finish()
            except turns.CallNotActive:
                await self.close()
                return
            await self.deliver(turn, gen)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("phone turn failed")
            if gen == self.gen and not self.closed:
                self.listener.set_preparing(False)  # stay on the line, keep listening

    def _turn_fut_done(self, fut: asyncio.Future) -> None:
        self.turn_futs.discard(fut)
        if not fut.cancelled():
            fut.exception()  # mark retrieved (turn_task logs real failures)

    async def deliver(self, turn, gen: int) -> None:
        if self.closed or gen != self.gen:
            return  # hung up, or the patient carried on: this reply is stale
        self.listener.set_preparing(False)
        if not turn.line:
            return
        self.set_pause(turn)
        if turn.ended:
            self.listener.barge_in = False  # the goodbye is never cut off by a cough, the TV or "achha ji"
        name = await self.speak(turn.audio_b64)
        if turn.ended:
            self.ended = True
            if name:
                try:
                    await asyncio.wait_for(self.mark_events[name].wait(), END_MARK_TIMEOUT)
                except asyncio.TimeoutError:
                    pass
            if self.call_sid:
                await asyncio.to_thread(telephony.hangup, self.call_sid)
            await self.close()

    def set_pause(self, turn) -> None:
        """How much quiet ends the answer to this question. LISTEN_END_MS shifts all of them when tuning."""
        tuning = settings.listen_end_ms - type(settings).model_fields["listen_end_ms"].default
        self.listener.end_ms = turn.pause_ms + tuning

    def start_turn(self, **kw) -> None:
        if kw.get("event") in ("silence", "noisy"):
            self.prev_pcm = b""  # nothing to amend if the patient speaks next
        self.listener.set_preparing(True)
        self.spawn(self.turn_task(self.gen, **kw), turn=True)

    # ---------- events from Twilio ----------
    async def on_start(self, msg: dict) -> None:
        t0 = asyncio.get_running_loop().time()
        st = msg.get("start", {})
        self.stream_sid, self.call_sid = st.get("streamSid"), st.get("callSid")
        try:
            self.call_id = int((st.get("customParameters") or {}).get("call_id"))
        except (TypeError, ValueError):
            log.warning("stream start without call_id")
            await self.close()
            return
        scorer = await asyncio.to_thread(make_scorer)  # loads the ONNX model: keep it off the event loop
        self.listener = Listener(scorer, barge_in=settings.phone_barge_in)
        try:
            turn = await asyncio.to_thread(self._db_start, self.call_id)
        except Exception:
            log.exception("could not start phone call %s", self.call_id)
            await self.close()
            return
        if turn is None:
            await self.close()
            return
        self.lang = turn.language
        self.set_pause(turn)
        await self.speak(turn.audio_b64)
        self.listen_from_ms = (asyncio.get_running_loop().time() - t0) * 1000

    async def on_media(self, msg: dict) -> None:
        if self.listener is None or self.closed:
            return
        ts = msg["media"].get("timestamp")  # ms since the stream started
        if ts is not None and float(ts) < self.listen_from_ms:
            return  # said before the greeting began: not an answer, and not a barge-in
        pcm = ulaw_to_pcm16(base64.b64decode(msg["media"]["payload"]))
        for ev in self.listener.feed(pcm):
            await self.on_listen(ev)

    async def on_listen(self, ev) -> None:
        if isinstance(ev, BargeIn):
            self.speak_gen += 1
            self.cur_mark = None
            self.ack_token = None
            self.listener.set_speaking(False)
            await self.send({"event": "clear", "streamSid": self.stream_sid})
            if self.listener.preparing:
                # interrupted the ack while a reply is being prepared: same as the patient carrying on
                self.gen += 1
                self.resumed = True
        elif isinstance(ev, Resume):
            self.gen += 1  # the reply being prepared is for half a sentence: drop it (the task still finishes)
            self.resumed = True
        elif isinstance(ev, Utterance):
            if self.resumed:
                self.resumed = False
                prev = self.last_turn_task
                if self.prev_pcm:  # the first half was an utterance: replace it with the whole sentence
                    self.prev_pcm = self.prev_pcm + ev.pcm
                    self.spawn(self.turn_task(self.gen, prev=prev, wav=pcm16_8k_to_wav(self.prev_pcm),
                                              speech_score=ev.peak, amend=True), turn=True)
                else:  # the first turn was silence/noisy: nothing to amend, a plain turn after it
                    self.prev_pcm = ev.pcm
                    self.spawn(self.turn_task(self.gen, prev=prev, wav=pcm16_8k_to_wav(ev.pcm),
                                              speech_score=ev.peak), turn=True)
                return
            self.prev_pcm = ev.pcm
            if ev.ms >= settings.listen_ack_min_ms:
                self.spawn(self.play_ack(self.gen))
            self.start_turn(wav=pcm16_8k_to_wav(ev.pcm), speech_score=ev.peak)
        elif isinstance(ev, Silence):
            self.start_turn(event="silence")
        elif isinstance(ev, Noisy):
            self.start_turn(event="noisy")

    def on_mark(self, msg: dict) -> None:
        name = (msg.get("mark") or {}).get("name")
        evt = self.mark_events.get(name)
        if evt:
            evt.set()
        if name and name == self.cur_mark:
            self.cur_mark = None
            if self.listener:
                self.listener.set_speaking(False)

    # ---------- shutdown ----------
    async def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.speak_gen += 1
        try:
            await self.ws.close()
        except Exception:
            pass

    async def finish(self) -> None:
        """Socket gone or stop received: end the call record once, drop in-flight work."""
        self.closed = True
        self.speak_gen += 1
        me = asyncio.current_task()
        for t in list(self.tasks):
            if t is not me:
                t.cancel()
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
        if self.turn_futs:  # a worker thread may still be committing: let it finish before the hung_up write
            try:
                await asyncio.wait_for(asyncio.shield(asyncio.gather(*self.turn_futs, return_exceptions=True)), 10)
            except (asyncio.TimeoutError, Exception):
                log.warning("turn thread still running at hang-up")
        if self.call_id is not None:
            try:
                await asyncio.to_thread(self._db_hung_up)
            except Exception:
                log.exception("could not close call %s", self.call_id)


_warned = False


def _signature_ok(ws: WebSocket) -> bool:
    global _warned
    token = settings.twilio_auth_token
    if not token:
        if not _warned:
            log.warning("TWILIO_AUTH_TOKEN not set: Twilio stream signatures are NOT checked")
            _warned = True
        return True
    from twilio.request_validator import RequestValidator
    base = (settings.public_api_url or "").rstrip("/")
    base = "wss://" + base.split("://", 1)[-1] if base else ""
    url = base + ws.url.path + (("?" + ws.url.query) if ws.url.query else "")
    return RequestValidator(token).validate(url, {}, ws.headers.get("x-twilio-signature", ""))


@router.websocket("/twilio/stream")
async def twilio_stream(ws: WebSocket):
    if not _signature_ok(ws):
        await ws.close(code=1008)
        return
    await ws.accept()
    s = PhoneSession(ws)
    try:
        while True:
            try:
                raw = await ws.receive_text()
            except (WebSocketDisconnect, RuntimeError):
                break  # patient hung up (or we closed the socket ourselves)
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            ev = msg.get("event")
            if ev == "start":
                await s.on_start(msg)
            elif ev == "media":
                await s.on_media(msg)
            elif ev == "mark":
                s.on_mark(msg)
            elif ev == "stop":
                break
            if s.closed and s.ended:
                break
    except Exception:
        log.exception("phone session crashed")
    finally:
        await s.finish()
