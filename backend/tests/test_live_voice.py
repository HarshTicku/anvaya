"""Gemini Live voice-to-voice: the engine side (LiveCall), the prompt and the session config. No network."""
from contextlib import contextmanager

import pytest

from app.engine import live_prompt
from app.models import Alert, Call, DoseEvent, Medicine, Patient
from app.schemas import NLUCore
from app import clock
from app.seed import seed
from app.services import live_voice
from app.services.live_voice import LiveCall


@pytest.fixture
def kamla(db, monkeypatch):
    seed(db)

    @contextmanager
    def same_session():
        yield db

    monkeypatch.setattr(live_voice, "session_factory", same_session)
    monkeypatch.setattr(live_voice.translate_later, "schedule", lambda call_id: None)
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


def started(kamla):
    lc, first, info = LiveCall.begin(patient_id=kamla.id, direction="outbound", slot="morning")
    return lc, first, info


def said(text, intent, confidence=0.9, **kw):
    return {"heard": "speech", "speaker": "patient", "patient_said": text, "intent": intent,
            "confidence": confidence, **kw}


def today(db, m):
    return db.query(DoseEvent).filter_by(medicine_id=m.id, date=clock.now().date(), slot="morning").one()


def med(db, p, brand):
    return db.query(Medicine).filter_by(patient_id=p.id, brand=brand).one()


def test_prompt_names_her_medicines_and_the_one_tool(db, kamla):
    lc, first, info = started(kamla)
    prompt = info["system_instruction"]
    m = med(db, kamla, "Metformin")
    assert f"id {m.id}: Metformin" in prompt and "Sharma ji" in prompt
    assert "submit_turn" in prompt and "word for word" in prompt
    assert first.line.startswith("Namaste Sharma ji") and first.ctx.expect == "yes_no"


def test_tool_matches_the_engine_schema():
    d = live_prompt.tool_declaration()
    props = d["parameters_json_schema"]["properties"]
    assert set(NLUCore.model_fields) <= set(props)          # every engine field can be reported
    assert d["behavior"] == "BLOCKING"                       # Gemini waits for the engine's line


def test_happy_path_goes_through_the_engine(db, kamla):
    lc, first, _ = started(kamla)
    sp = lc.submit(said("haan boliye", "yes"))
    assert sp.line == "Metformin, safed gol goli, le li?"
    m = med(db, kamla, "Metformin")
    sp = lc.submit(said("haan le li", "taken", medicine_id=m.id, status="taken"))
    assert "Amlodipine" in sp.line
    assert today(db, m).status == "taken"
    tr = db.get(Call, lc.call_id).transcript
    assert any(x["speaker"] == "patient" and x["provider"] == "gemini-live" for x in tr)


def test_fixed_red_flag_rule_runs_even_if_gemini_misses_it(db, kamla):
    lc, _, _ = started(kamla)
    lc.submit(said("haan", "yes"))
    sp = lc.submit(said("haan le li, par seene mein dard ho raha hai", "taken", status="taken"))  # no symptoms reported
    assert sp.ended and "108" in sp.line
    assert db.query(Alert).filter_by(priority="red", call_id=lc.call_id).count() == 1


def test_red_flag_in_geminis_own_transcript_counts_too(db, kamla):
    lc, _, _ = started(kamla)
    lc.submit(said("haan", "yes"))
    sp = lc.submit(said("haan le li", "taken", status="taken"), also_heard="haan le li seene mein dard hai")
    assert sp.ended and "108" in sp.line


def test_emergency_without_her_words_is_dropped(db, kamla):
    lc, _, _ = started(kamla)
    lc.submit(said("haan", "yes"))
    sp = lc.submit(said("haan le li", "taken", status="taken", symptoms=["chest_pain"]))
    assert not sp.ended and "Amlodipine" in sp.line


def test_asked_repeat_repeats_the_line_then_counts_as_not_understood(db, kamla):
    lc, first, _ = started(kamla)
    a = lc.submit({"heard": "asked_repeat", "patient_said": "kya? phir se boliye", "intent": "unclear", "confidence": 0})
    b = lc.submit({"heard": "asked_repeat", "patient_said": "kya?", "intent": "unclear", "confidence": 0})
    assert a.line == b.line == first.line and "slower" in a.delivery
    c = lc.submit({"heard": "asked_repeat", "patient_said": "kya?", "intent": "unclear", "confidence": 0})
    assert c.line != first.line  # third time: the engine re-asks in its simple yes/no form


def test_asked_to_wait_waits_without_moving_on(db, kamla):
    lc, _, _ = started(kamla)
    lc.submit(said("haan", "yes"))
    sp = lc.submit({"heard": "asked_to_wait", "patient_said": "ruko ek minute", "intent": "unclear", "confidence": 0})
    assert sp.wait and sp.line == "Ji, main ruki hoon. Aaram se."
    m = med(db, kamla, "Metformin")
    nxt = lc.submit(said("haan le li", "taken", medicine_id=m.id, status="taken"))
    assert "Amlodipine" in nxt.line  # still on Metformin's question when she came back


def test_unclear_audio_asks_to_bring_phone_closer_then_reasks(db, kamla):
    lc, _, _ = started(kamla)
    lc.submit(said("haan", "yes"))
    a = lc.submit({"heard": "unclear_audio", "patient_said": "", "intent": "unclear", "confidence": 0})
    assert "Aawaz saaf nahi" in a.line
    b = lc.submit({"heard": "unclear_audio", "patient_said": "", "intent": "unclear", "confidence": 0})
    assert "li ya nahi" in b.line  # the simple re-ask, never a guess


def test_unsure_answer_is_never_saved_as_taken(db, kamla):
    lc, _, _ = started(kamla)
    lc.submit(said("haan", "yes"))
    m = med(db, kamla, "Metformin")
    lc.submit(said("woh... shayad", "taken", confidence=0.4, status="taken"))
    lc.submit(said("pata nahi", "taken", confidence=0.3, status="taken"))
    assert today(db, m).status == "unclear"
    assert db.query(Alert).filter_by(type="unclear", call_id=lc.call_id).count() == 1


def test_bad_tool_arguments_mean_unclear():
    r = live_voice.to_result({"intent": "taken", "medicine_id": "abc", "confidence": 0.9, "status": "nonsense"})
    assert r.intent == "unclear" and r.confidence == 0.0
    r = live_voice.to_result({"intent": "taken", "medicine_id": 2.0, "confidence": 0.9})
    assert r.medicine_id == 2


def test_two_silences_end_the_call_and_schedule_a_retry(db, kamla):
    lc, _, _ = started(kamla)
    a = lc.silence()
    assert "Aawaz aa rahi" in a.line and not a.ended
    b = lc.silence()
    assert b.ended


def test_health_reports_live_mode_off_without_a_key(client):
    p = client.get("/health/providers").json()
    assert p["voice_live"] is False and p["voice_live_model"] == "gemini-4-live"


def test_only_the_apps_own_pages_may_open_a_session():
    from app.routers.voice_live import _origin_ok
    assert _origin_ok("http://localhost:3010")
    assert _origin_ok("https://anvaya-amber.vercel.app")
    assert not _origin_ok("https://evil.example.com")
    assert not _origin_ok(None)


def test_session_config_builds():
    from google.genai import types
    c = live_voice.connect_config("x")
    assert c.tools[0].function_declarations[0].behavior == types.Behavior.BLOCKING
    assert c.input_audio_transcription is not None and c.output_audio_transcription is not None
    aad = c.realtime_input_config.automatic_activity_detection
    assert aad.start_of_speech_sensitivity == types.StartSensitivity.START_SENSITIVITY_HIGH


def test_drift_check():
    assert not live_voice.drifted("Metformin, safed gol goli, le li?", "Metformin, safed gol goli, le li?")
    assert live_voice.drifted("Aapko doctor se milna chahiye", "Metformin, safed gol goli, le li?")


# ---------------------------------------------------------------- the async bridge, against a fake Gemini session
class FakeGemini:
    """Speaks every line it is given (audio + transcript + turn_complete); after each line, the next scripted
    patient answer arrives as a submit_turn tool call. Mirrors the SDK: receive() stops at turn_complete."""

    def __init__(self, answers):
        import asyncio
        self.q, self.answers, self.spoken, self.tool_replies = asyncio.Queue(), list(answers), [], []

    def _speak(self, text):
        from google.genai import types
        self.spoken.append(text)
        self.q.put_nowait(types.LiveServerMessage(server_content=types.LiveServerContent(
            model_turn=types.Content(parts=[types.Part(inline_data=types.Blob(data=b"\x00\x01" * 8, mime_type="audio/pcm"))]),
            output_transcription=types.Transcription(text=text), turn_complete=True)))
        if self.answers:
            self.q.put_nowait(types.LiveServerMessage(tool_call=types.LiveServerToolCall(function_calls=[
                types.FunctionCall(id=str(len(self.spoken)), name="submit_turn", args=self.answers.pop(0))])))

    async def send_client_content(self, turns, turn_complete):
        text = turns.parts[0].text
        self._speak(text.split("«", 1)[1].split("»", 1)[0])

    async def send_tool_response(self, function_responses):
        r = function_responses[0].response
        self.tool_replies.append(r)
        if r.get("say"):
            self._speak(r["say"])

    async def send_realtime_input(self, **kw):
        pass

    async def receive(self):
        while True:
            m = await self.q.get()
            yield m
            if m.server_content and m.server_content.turn_complete:
                return


class FakePage:
    def __init__(self):
        import asyncio
        self.sent, self.audio, self.inbox = [], 0, asyncio.Queue()

    async def send_text(self, t):
        import json
        self.sent.append(json.loads(t))

    async def send_bytes(self, b):
        self.audio += 1

    async def receive(self):
        return await self.inbox.get()


def test_bridge_runs_a_whole_call_to_a_red_flag(db, kamla, monkeypatch):
    import asyncio
    monkeypatch.setattr(live_voice.settings, "live_silence_s", 60.0)
    lc, first, _ = started(kamla)
    m = med(db, kamla, "Metformin")
    gem = FakeGemini([said("haan boliye", "yes"),
                      said("haan le li, par seene mein dard hai", "taken", medicine_id=m.id, status="taken")])
    page = FakePage()

    async def go():
        b = live_voice.Bridge(page, gem, lc)
        await asyncio.wait_for(b.run(first), timeout=10)

    asyncio.run(go())
    assert gem.spoken[0].startswith("Namaste Sharma ji")
    assert gem.spoken[1] == "Metformin, safed gol goli, le li?"
    assert "108" in gem.spoken[2] and gem.tool_replies[-1]["end_call"] is True
    assert "answer_guide" in gem.tool_replies[0] and "taken" in gem.tool_replies[0]["answer_guide"]
    said_lines = [x["text"] for x in page.sent if x["type"] == "line" and x["speaker"] == "patient"]
    assert said_lines == ["haan boliye", "haan le li, par seene mein dard hai"]
    assert page.audio == 3
    call = db.get(Call, lc.call_id)
    assert call.outcome == "red_flag" and call.status == "completed"


# ---------------------------------------------------------------- she called Anvaya: the call still covers her doses
def called(kamla, slot="morning"):
    return LiveCall.begin(patient_id=kamla.id, direction="inbound", slot=slot)


def test_the_real_test_call_now_moves_into_her_doses(db, kamla):
    """Pet dard -> "dawa kha li aaj ki" used to get "I'm here for health and medicines" and a loop of "aur kuch?"."""
    lc, first, _ = called(kamla)
    assert "kya baat hai" in first.line
    a = lc.submit(said("Pet dard ho raha hai.", "concern", symptoms=["stomach_pain"]))
    assert "Aur kuch" in a.line
    b = lc.submit(said("Dawa kha li aaj ki.", "taken", status="taken", extra_topic="medicine", confidence=0.85))
    assert "Ek-ek karke dawai" in b.line and "Metformin" in b.line


def test_medicine_talk_marked_off_topic_still_starts_the_check_in(db, kamla):
    lc, _, _ = called(kamla)
    sp = lc.submit(said("dawai ki baat hai", "off_topic", extra_topic="medicine"))
    assert "sehat aur dawai ki baat ke liye" not in sp.line and "Metformin" in sp.line


def test_nothing_more_to_say_covers_todays_doses_before_goodbye(db, kamla):
    lc, _, _ = called(kamla)
    lc.submit(said("ghutne mein dard hai", "concern", symptoms=["knee_pain"]))
    sp = lc.submit(said("nahi, bas itna hi", "no"))
    assert sp.line.startswith("Achha ji. Jaane se pehle") and "Metformin" in sp.line
    ids = {m.brand: m.id for m in db.query(Medicine).filter_by(patient_id=kamla.id)}
    lc.submit(said("haan le li", "taken", status="taken", medicine_id=ids["Metformin"]))
    lc.submit(said("haan le li", "taken", status="taken", medicine_id=ids["Amlodipine"]))
    count = lc.submit(said("haan le li", "taken", status="taken", medicine_id=ids["Thyroxine"]))
    assert "Kitni goliyan bachi" in count.line   # Amlodipine is running low
    assert "sahi hai na" in lc.submit(said("das", "number", value=10)).line
    last = lc.submit(said("haan", "yes"))
    assert last.ended and "bata dungi" in last.line   # she raised a concern: the family will hear it
    assert today(db, db.get(Medicine, ids["Thyroxine"])).status == "taken"


def test_doses_already_answered_today_are_not_asked_again(db, kamla):
    lc, _, _ = called(kamla)
    for m in db.query(Medicine).filter_by(patient_id=kamla.id):
        if "morning" in (m.times or []):
            db.add(DoseEvent(patient_id=kamla.id, medicine_id=m.id, date=clock.now().date(), slot="morning", status="taken"))
    db.commit()
    lc.submit(said("ghutne mein dard hai", "concern"))
    sp = lc.submit(said("nahi", "no"))
    assert sp.ended and "bata dungi" in sp.line


def test_prompt_knows_the_apps_purpose_and_her_day(db, kamla):
    _, _, info = called(kamla)
    p = info["system_instruction"]
    assert "WHAT ANVAYA IS FOR" in p and "SHE called Anvaya" in p
    assert "Today so far" in p and "Metformin (morning)" in p
    assert "seene mein jalan" in p
