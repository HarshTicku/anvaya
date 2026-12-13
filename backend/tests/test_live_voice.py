"""Gemini Live voice-to-voice: the engine side (LiveCall), the prompt and the session config. No network."""
from contextlib import contextmanager

import pytest

from app.engine import live_prompt
from app.models import Alert, Call, DoseEvent, Medicine, Patient, Symptom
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


def test_default_is_the_pipeline_even_with_a_gemini_key_for_it(client, monkeypatch):
    monkeypatch.setattr(live_voice.settings, "gemini_api_key", "pipeline-key")   # used by STT/LLM/TTS, not S2S
    p = client.get("/health/providers").json()
    assert p["voice_live"] is False and p["voice_live_model"] == "gemini-4-live"


def test_its_own_key_switches_the_browser_phone_to_voice_to_voice(client, monkeypatch):
    monkeypatch.setattr(live_voice.settings, "gemini_live_api_key", "live-key")
    assert client.get("/health/providers").json()["voice_live"] is True
    monkeypatch.setattr(live_voice.settings, "gemini_live_api_key", "  ")        # blank line in .env = off
    assert client.get("/health/providers").json()["voice_live"] is False


def test_without_the_key_the_socket_says_voice_live_off(client, kamla):
    with client.websocket_connect(f"/voice-live?patient_id={kamla.id}", headers={"origin": "http://localhost:3000"}) as ws:
        assert ws.receive_json() == {"type": "error", "error": "voice_live_off"}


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


# ---------------------------------------------------------------- every call: medicines first, then follow-ups
def called(kamla, slot="morning"):
    return LiveCall.begin(patient_id=kamla.id, direction="inbound", slot=slot)


def ids(db, kamla):
    return {m.brand: m.id for m in db.query(Medicine).filter_by(patient_id=kamla.id)}


@pytest.mark.followup
def test_when_she_calls_anvaya_still_starts_with_her_medicines(db, kamla):
    """The real test call: "kya baat hai?" -> "aur kuch?" -> "aur kuch?" never got to her medicines."""
    lc, first, _ = called(kamla)
    assert first.line == ("Namaste Sharma ji, main Anvaya. Pehle aaj ki dawai pooch leti hoon, phir aapki baat sunti hoon. "
                          "Metformin, safed gol goli, le li?")


@pytest.mark.followup
def test_a_whole_call_she_started_medicines_follow_ups_then_her_concern(db, kamla):
    lc, _, _ = called(kamla)
    i = ids(db, kamla)
    lc.submit(said("haan le li", "taken", status="taken", medicine_id=i["Metformin"]))
    lc.submit(said("haan", "taken", status="taken", medicine_id=i["Amlodipine"]))
    fu = lc.submit(said("haan le li", "taken", status="taken", medicine_id=i["Thyroxine"]))
    assert fu.line == "Kal aapne chakkar ki baat batayi thi. Ab kaisa hai?"      # her dizziness from yesterday
    assert fu.ctx.expect == "followup"
    sleep = lc.submit(said("abhi bhi aata hai", "wellbeing", wellbeing_ok=False, symptoms=["dizziness"]))
    assert sleep.line.startswith("Achha, abhi bhi hai. Main aapke bete ko bata dungi.") and "neend" in sleep.line.lower()
    assert db.query(Alert).filter(Alert.call_id == lc.call_id, Alert.message.like("Follow-up: dizziness%")).count() == 1
    lc.submit(said("theek", "wellbeing", wellbeing_ok=True))
    count = lc.submit(said("theek", "wellbeing", wellbeing_ok=True))
    assert "Kitni goliyan bachi" in count.line                                  # Amlodipine is running low
    lc.submit(said("das", "number", value=10))
    anything = lc.submit(said("haan", "yes"))
    assert anything.line.endswith("Aur kuch batana hai?")
    more = lc.submit(said("pet dard ho raha hai", "concern", symptoms=["stomach_pain"]))
    assert "Aur kuch batana hai?" in more.line
    bye = lc.submit(said("nahi bas", "no"))
    assert bye.ended and "bata dungi" in bye.line


@pytest.mark.followup
def test_follow_up_better_is_not_counted_again(db, kamla):
    lc, _, _ = started(kamla)
    i = ids(db, kamla)
    lc.submit(said("haan", "yes"))
    for b in ("Metformin", "Amlodipine", "Thyroxine"):
        lc.submit(said("haan le li", "taken", status="taken", medicine_id=i[b]))
    before = db.query(Symptom).filter_by(patient_id=kamla.id, name="dizziness").count()
    nxt = lc.submit(said("ab theek hai", "wellbeing", wellbeing_ok=True))
    assert nxt.line.startswith("Yeh sunke achha laga.") and "neend" in nxt.line.lower()
    assert db.query(Symptom).filter_by(patient_id=kamla.id, name="dizziness").count() == before


@pytest.mark.followup
def test_scheduled_call_asks_the_follow_up_after_the_doses(db, kamla):
    lc, _, _ = started(kamla)
    i = ids(db, kamla)
    lc.submit(said("haan", "yes"))
    lines = [lc.submit(said("haan le li", "taken", status="taken", medicine_id=i[b])).line
             for b in ("Metformin", "Amlodipine", "Thyroxine")]
    assert lines[-1] == "Kal aapne chakkar ki baat batayi thi. Ab kaisa hai?"


@pytest.mark.followup
def test_doses_already_answered_today_go_straight_to_her_concern(db, kamla):
    for m in db.query(Medicine).filter_by(patient_id=kamla.id):
        if "morning" in (m.times or []):
            db.add(DoseEvent(patient_id=kamla.id, medicine_id=m.id, date=clock.now().date(), slot="morning", status="taken"))
    db.commit()
    lc, first, _ = called(kamla)
    assert first.line == "Namaste Sharma ji, main Anvaya. Boliye, kya baat hai?"
    sp = lc.submit(said("dawai ki baat hai", "off_topic", extra_topic="medicine"))
    assert "sehat aur dawai ki baat ke liye" not in sp.line      # medicine talk is never "not health"


def test_prompt_knows_the_apps_purpose_and_her_day(db, kamla):
    _, _, info = called(kamla)
    p = info["system_instruction"]
    assert "WHAT ANVAYA IS FOR" in p and "for her medicines first" in p
    assert "Today so far" in p and "Metformin (morning)" in p
    assert "seene mein jalan" in p and "Ab kaisa hai?" in p
