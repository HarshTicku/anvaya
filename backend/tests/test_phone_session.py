"""PhoneSession over a fake Twilio socket: no network, no real VAD, no real turn pipeline."""
import base64
import json
import threading
import time

import numpy as np
import pytest
from sqlalchemy.orm import sessionmaker

from app import clock
from app.models import Call, Patient
from app.routers import twilio_stream
from app.schemas import TurnOut
from app.services import telephony, turns
from app.services.phone_audio import ulaw_frames

SID, CALL_SID = "MZ1", "CA1"
LOUD = None


def _frame(loud: bool) -> str:
    import audioop
    pcm = (np.sin(np.arange(160) / 3.0) * 9000).astype("<i2").tobytes() if loud else b"\x00\x00" * 160
    return base64.b64encode(audioop.lin2ulaw(pcm, 2)).decode()


def media(loud: bool) -> str:
    return json.dumps({"event": "media", "streamSid": SID, "media": {"payload": _frame(loud)}})


def fake_audio() -> str:
    return base64.b64encode(b"\x7f" * 480).decode()  # 3 frames


def turn(line="Ji bataiye", ended=False) -> TurnOut:
    return TurnOut(call_id=1, line=line, line_en=line, step="s", listen=not ended, ended=ended,
                   language="hi", audio_b64=fake_audio() if line else None)


@pytest.fixture
def env(db, monkeypatch):
    p = Patient(name="Kamla", honorific="Kamla ji", language="hi", call_channel="phone")
    db.add(p)
    db.flush()
    call = Call(patient_id=p.id, status="ringing", scheduled_at=clock.now())
    db.add(call)
    db.commit()
    factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    monkeypatch.setattr(twilio_stream, "session_factory", factory)
    monkeypatch.setattr(twilio_stream, "make_scorer",
                        lambda: (lambda pcm: 0.9 if np.abs(np.frombuffer(pcm, "<i2")).mean() > 1000 else 0.0))
    monkeypatch.setattr(turns, "start_call_turn", lambda db, call, tts_format="wav": turn("Namaste"))
    monkeypatch.setattr(twilio_stream.speech, "tts", lambda text, lang, fmt="wav": (fake_audio(), "fake"))
    hung = []
    monkeypatch.setattr(telephony, "hangup", lambda sid: hung.append(sid))
    monkeypatch.setattr(twilio_stream.settings, "phone_barge_in", True)
    calls = []

    class E:
        pass
    e = E()
    e.db, e.call_id, e.hung, e.run_calls = db, call.id, hung, calls
    return e


def start_msg(call_id):
    return json.dumps({"event": "start", "start": {"streamSid": SID, "callSid": CALL_SID,
                                                   "customParameters": {"call_id": str(call_id)}}})


def read_until_mark(ws, name):
    seen = []
    while True:
        m = json.loads(ws.receive_text())
        seen.append(m)
        if m["event"] == "mark" and m["mark"]["name"] == name:
            return seen


def row(e):
    e.db.expire_all()
    return e.db.get(Call, e.call_id)


def test_start_sends_greeting_and_marks_call_in_progress(client, env):
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(json.dumps({"event": "connected"}))
        ws.send_text(start_msg(env.call_id))
        seen = read_until_mark(ws, "line-1")
        assert [m["event"] for m in seen] == ["media", "media", "media", "mark"]
        assert seen[0]["streamSid"] == SID
        c = row(env)
        assert (c.status, c.channel, c.twilio_sid) == ("in_progress", "phone", CALL_SID)
        ws.send_text(json.dumps({"event": "stop"}))


def test_utterance_runs_one_turn_and_speaks_the_reply(client, env, monkeypatch):
    seen_kw = []

    def run(db, call, tts_format="wav", **kw):
        seen_kw.append((kw, tts_format))
        return turn("Dawa li?")
    monkeypatch.setattr(turns, "run_turn", run)
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(start_msg(env.call_id))
        read_until_mark(ws, "line-1")
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": "line-1"}}))
        for _ in range(50):   # 1 s of speech
            ws.send_text(media(True))
        for _ in range(100):  # 2 s quiet
            ws.send_text(media(False))
        seen = read_until_mark(ws, "line-2")
        assert sum(m["event"] == "media" for m in seen) >= 3  # ack and/or reply frames
        ws.send_text(json.dumps({"event": "stop"}))
    assert len(seen_kw) == 1
    kw, fmt = seen_kw[0]
    assert fmt == "ulaw8k" and kw["wav"][:4] == b"RIFF" and kw["speech_score"] >= 0.6


def test_hangup_during_turn_ends_call_once_and_sends_nothing(client, env, monkeypatch):
    gate, entered = threading.Event(), threading.Event()

    def run(db, call, **kw):
        entered.set()
        gate.wait(5)
        return turn("late reply")
    monkeypatch.setattr(turns, "run_turn", run)
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(start_msg(env.call_id))
        read_until_mark(ws, "line-1")
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": "line-1"}}))
        for _ in range(50):
            ws.send_text(media(True))
        for _ in range(100):
            ws.send_text(media(False))
        assert entered.wait(5)
        threading.Timer(0.3, gate.set).start()  # the turn finishes while the server is hanging up: it is awaited
        ws.send_text(json.dumps({"event": "stop"}))
        for _ in range(200):  # the server side finishes just after the stop (keep the socket scope open)
            if row(env).status == "completed":
                break
            time.sleep(0.02)
    c = row(env)
    assert (c.status, c.outcome) == ("completed", "hung_up")
    assert env.hung == []  # no hang-up for a call the patient already left


def test_ended_turn_hangs_up_after_its_mark(client, env, monkeypatch):
    monkeypatch.setattr(turns, "run_turn", lambda db, call, **kw: turn("Dhanyavaad", ended=True))
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(start_msg(env.call_id))
        read_until_mark(ws, "line-1")
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": "line-1"}}))
        for _ in range(50):
            ws.send_text(media(True))
        for _ in range(100):
            ws.send_text(media(False))
        read_until_mark(ws, "line-2")
        assert env.hung == []  # waits for the mark to come back
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": "line-2"}}))
        for _ in range(100):
            if env.hung:
                break
            time.sleep(0.02)
    assert env.hung == [CALL_SID]


def _burst(ws, loud_frames=50, quiet_frames=100):
    for _ in range(loud_frames):
        ws.send_text(media(True))
    for _ in range(quiet_frames):
        ws.send_text(media(False))


def test_resume_while_preparing_drops_first_reply_and_amends_with_both_utterances(client, env, monkeypatch):
    monkeypatch.setattr(twilio_stream.settings, "listen_ack_min_ms", 10**9)  # no ack: keep it deterministic
    gate, entered = threading.Event(), threading.Event()
    calls = []

    def run(db, call, tts_format="wav", **kw):
        calls.append(kw)
        if len(calls) == 1:
            entered.set()
            gate.wait(5)
            return turn("FIRST half reply")
        return turn("SECOND whole reply")
    monkeypatch.setattr(turns, "run_turn", run)
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(start_msg(env.call_id))
        read_until_mark(ws, "line-1")
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": "line-1"}}))
        _burst(ws)                      # first half; its turn is prepared (blocked)
        assert entered.wait(5)
        _burst(ws)                      # patient carries on: Resume, then a second Utterance
        time.sleep(0.3)                 # let the server consume it all while the first turn is still running
        gate.set()
        seen = read_until_mark(ws, "line-2")
        ws.send_text(json.dumps({"event": "stop"}))
    assert len(calls) == 2
    assert not calls[0].get("amend") and calls[1]["amend"] is True
    assert len(calls[1]["wav"]) > len(calls[0]["wav"]) * 1.5  # both utterances in the amended wav
    assert [m["mark"]["name"] for m in seen if m["event"] == "mark"] == ["line-2"]  # first result never spoken


def test_resume_after_silence_turn_sends_a_plain_turn(client, env, monkeypatch):
    monkeypatch.setattr(twilio_stream.settings, "listen_ack_min_ms", 10**9)
    gate, entered = threading.Event(), threading.Event()
    calls = []

    def run(db, call, tts_format="wav", **kw):
        calls.append(kw)
        if len(calls) == 1:
            entered.set()
            gate.wait(5)
            return turn("Aap theek hain?")
        return turn("Accha")
    monkeypatch.setattr(turns, "run_turn", run)
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(start_msg(env.call_id))
        read_until_mark(ws, "line-1")
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": "line-1"}}))
        for _ in range(420):            # 8.4 s of quiet: a silence turn
            ws.send_text(media(False))
        assert entered.wait(5)
        _burst(ws)                      # patient finally speaks while the silence reply is prepared
        time.sleep(0.3)
        gate.set()
        read_until_mark(ws, "line-2")
        ws.send_text(json.dumps({"event": "stop"}))
    assert len(calls) == 2
    assert calls[0] == {"event": "silence"}
    assert not calls[1].get("amend") and calls[1]["wav"][:4] == b"RIFF"


def test_start_with_a_foreign_call_sid_is_refused_and_call_unchanged(client, env):
    c = row(env)
    c.twilio_sid = "CA_OTHER"
    env.db.commit()
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(start_msg(env.call_id))   # callSid CA1 != stored CA_OTHER
        with pytest.raises(Exception):
            ws.receive_text()                  # server closed the socket without a greeting
    c = row(env)
    assert (c.status, c.channel, c.twilio_sid) == ("ringing", c.channel, "CA_OTHER")
    assert c.channel != "phone" and c.started_at is None


def test_phone_waits_as_long_as_the_question_asks(client, env, monkeypatch):
    """A yes/no question ends the patient's turn after 1 s of quiet, an open one only after longer."""
    started = []

    def greeting(db, call, tts_format="wav"):
        t = turn("Namaste")
        t.pause_ms = 1000
        return t
    monkeypatch.setattr(turns, "start_call_turn", greeting)

    def run(db, call, tts_format="wav", **kw):
        started.append(kw)
        return turn("Dawa li?")
    monkeypatch.setattr(turns, "run_turn", run)
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(start_msg(env.call_id))
        read_until_mark(ws, "line-1")
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": "line-1"}}))
        _burst(ws, loud_frames=50, quiet_frames=60)     # 1.2 s of quiet: enough for yes/no, not the 1.5 s default
        read_until_mark(ws, "line-2")
        assert len(started) == 1
        ws.send_text(json.dumps({"event": "stop"}))


def test_noise_during_the_goodbye_does_not_cut_it_off(client, env, monkeypatch):
    monkeypatch.setattr(turns, "run_turn", lambda db, call, **kw: turn("Namaste", ended=True))
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(start_msg(env.call_id))
        read_until_mark(ws, "line-1")
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": "line-1"}}))
        _burst(ws)
        read_until_mark(ws, "line-2")
        _burst(ws, loud_frames=60, quiet_frames=0)   # loud over the goodbye: a cough, TV, "achha ji"
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": "line-2"}}))
        after = []
        try:
            while True:
                after.append(json.loads(ws.receive_text())["event"])
        except Exception:  # noqa: BLE001 - the server closes the socket once it has hung up
            pass
    assert "clear" not in after                      # "clear" makes Twilio drop the rest of the goodbye
    assert env.hung == [CALL_SID]


def test_hello_said_before_the_greeting_started_is_ignored(client, env, monkeypatch):
    """Twilio queues the patient's "Hello?" while the greeting is prepared; it must not count as an answer
    (or barge in on the greeting). Only audio stamped after the greeting began is heard."""
    import time as _t
    monkeypatch.setattr(turns, "start_call_turn",
                        lambda db, call, tts_format="wav": (_t.sleep(1.0), turn("Namaste"))[1])
    runs = []
    monkeypatch.setattr(turns, "run_turn", lambda db, call, tts_format="wav", **kw: (runs.append(kw), turn("Dawa li?"))[1])

    def stamped(loud, ms):
        return json.dumps({"event": "media", "streamSid": SID,
                           "media": {"payload": _frame(loud), "timestamp": str(ms)}})
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(start_msg(env.call_id))
        for i in range(40):  # "Hello? Haan bolo" (0.8 s) while the greeting was being prepared
            ws.send_text(stamped(True, i * 20))
        read_until_mark(ws, "line-1")
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": "line-1"}}))
        base = 10_000
        for i in range(50):   # the real answer, after the greeting
            ws.send_text(stamped(True, base + i * 20))
        for i in range(100):
            ws.send_text(stamped(False, base + 1000 + i * 20))
        seen = read_until_mark(ws, "line-2")
        ws.send_text(json.dumps({"event": "stop"}))
    assert not any(m["event"] == "clear" for m in seen)
    assert len(runs) == 1 and runs[0].get("event") is None
