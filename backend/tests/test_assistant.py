"""The family voice assistant: understood by fixed rules here (no LLM key in tests), nothing changes before a yes,
and summaries come only from recorded data."""
import pytest

from app.models import Medicine, Patient
from app.schemas import CareAction
from app.seed import seed
from app.services import assistant, care_rules


@pytest.fixture
def kamla(db):
    seed(db)
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


def _med(p, brand):
    return next(m for m in p.medicines if m.brand == brand and m.active)


@pytest.mark.parametrize("text, intent, period", [
    ("Maa kaisi hain aaj?", "summary", "today"),
    ("How was she this week?", "summary", "week"),
    ("last month ka report sunao", "summary", "month"),
    ("haan kar do", "confirm", None),
    ("nahi, rehne do", "cancel", None),
    ("blah blah", "unclear", None),
])
def test_rules_intents(kamla, text, intent, period):
    r = care_rules.parse(text, [m for m in kamla.medicines if m.active])
    assert r.intent == intent
    assert r.period == period


@pytest.mark.parametrize("text, kind, check", [
    ("Amlodipine ka stock 30 kar do", "set_stock", lambda a: a.value == 30),
    ("Amlodipine ki 20 aur goliyan aa gayi", "add_stock", lambda a: a.value == 20),
    ("evening call 9 baje kar do", "set_call_time", lambda a: (a.slot, a.time) == ("evening", "21:00")),
    ("shaam ka call saade 8 kar do", "set_call_time", lambda a: a.time == "20:30"),
    ("morning call 7:30 am", "set_call_time", lambda a: (a.slot, a.time) == ("morning", "07:30")),
    ("abhi call karo", "ring_now", lambda a: True),
    ("Amlodipine band kar do", "remove_medicine", lambda a: True),
    ("Atorvastatin 10 mg raat ko add karo", "add_medicine", lambda a: (a.name, a.dose, a.times) == ("Atorvastatin", "10 mg", ["evening"])),
    ("Thyroxine dose 75 mcg kar do", "set_dose", lambda a: a.dose == "75 mcg"),
    ("Metformin sirf subah", "set_med_times", lambda a: a.times == ["morning"]),
    ("sugar max 300 kar do", "set_limit", lambda a: (a.limit, a.value) == ("sugar_max", 300)),
])
def test_rules_changes(kamla, text, kind, check):
    r = assistant.understand(None, kamla, text)
    assert r.intent == "change" and len(r.actions) == 1
    assert r.actions[0].kind == kind and check(r.actions[0])


def test_two_changes_in_one_sentence(kamla):
    r = assistant.understand(None, kamla, "Amlodipine band karo aur Atorvastatin 10 mg add karo")
    assert [a.kind for a in r.actions] == ["remove_medicine", "add_medicine"]


def test_invalid_values_are_dropped_not_guessed(kamla):
    meds = {m.id: m for m in kamla.medicines if m.active}
    assert assistant._valid(CareAction(kind="set_stock", medicine_id=9999, value=10), meds) is None
    assert assistant._valid(CareAction(kind="set_limit", limit="sugar_max", value=5000), meds) is None
    assert assistant._valid(CareAction(kind="set_call_time", slot="evening", time="25:00"), meds) is None
    assert assistant.understand(None, kamla, "sugar max 5000 kar do").intent == "unclear"


def test_ask_proposes_but_changes_nothing(client, db, kamla):
    amlo = _med(kamla, "Amlodipine")
    before = amlo.stock
    r = client.post(f"/assistant/{kamla.id}/ask", data={"text": "Amlodipine ka stock 30 kar do", "lang": "en"}).json()
    assert r["intent"] == "change"
    assert r["proposals"][0]["after"] == "30 tablets"
    assert "Shall I" in r["reply"]
    db.refresh(amlo)
    assert amlo.stock == before


def test_apply_then_undo(client, db, kamla):
    amlo = _med(kamla, "Amlodipine")
    before = amlo.stock
    r = client.post(f"/assistant/{kamla.id}/apply",
                    json={"actions": [{"kind": "set_stock", "medicine_id": amlo.id, "value": 30}], "lang": "hi"}).json()
    assert r["reply"].startswith("Ho gaya")
    db.refresh(amlo)
    assert amlo.stock == 30
    assert next(f for f in r["patient"]["forecast"] if f["brand"] == "Amlodipine")["low"] is False
    client.post(f"/assistant/{kamla.id}/apply", json={"actions": r["undo"]})
    db.refresh(amlo)
    assert amlo.stock == before


def test_call_time_and_limit_go_through_patient_rules(client, db, kamla):
    r = client.post(f"/assistant/{kamla.id}/apply", json={"actions": [
        {"kind": "set_call_time", "slot": "evening", "time": "21:00"},
        {"kind": "set_limit", "limit": "sugar_max", "value": 300}]}).json()
    assert len(r["done"]) == 2
    db.refresh(kamla)
    assert kamla.call_times["evening"] == "21:00" and kamla.limits["sugar_max"] == 300


def test_add_and_remove_medicine(client, db, kamla):
    r = client.post(f"/assistant/{kamla.id}/apply", json={"actions": [
        {"kind": "add_medicine", "name": "Atorvastatin", "dose": "10 mg", "times": ["evening"]}]}).json()
    new = db.query(Medicine).filter_by(patient_id=kamla.id, brand="Atorvastatin").one()
    assert new.active and new.times == ["evening"]
    client.post(f"/assistant/{kamla.id}/apply", json={"actions": r["undo"]})
    db.refresh(new)
    assert new.active is False


def test_summary_is_from_data_and_gives_no_advice(client, kamla):
    for period in ("today", "week", "month"):
        for lang in ("en", "hi"):
            s = client.get(f"/assistant/{kamla.id}/summary", params={"period": period, "lang": lang, "speak": False}).json()
            assert s["reply"] and s["summary"]["facts"]["period"] == period
            assert s["audio_b64"] is None  # no TTS key in tests: the browser speaks it
    week = client.get(f"/assistant/{kamla.id}/summary", params={"period": "week", "speak": False}).json()
    assert f"{week['summary']['facts']['pct']}%" in week["reply"]
    assert "Amlodipine runs out" in week["reply"]  # seeded with low stock
    assert week["summary"]["lines"][-1] == "For anything medical, please check with the doctor."


def test_ask_summary_and_unclear(client, kamla):
    r = client.post(f"/assistant/{kamla.id}/ask", data={"text": "How was she this week?"}).json()
    assert r["intent"] == "summary" and r["summary"]["facts"]["period"] == "week"
    r = client.post(f"/assistant/{kamla.id}/ask", data={"text": "what's the weather"}).json()
    assert r["intent"] == "unclear" and r["proposals"] == []


def test_ask_audio_without_stt_is_424(client, kamla):
    r = client.post(f"/assistant/{kamla.id}/ask", files={"audio": ("a.wav", b"RIFF0000WAVE", "audio/wav")})
    assert r.status_code == 424


def test_ring_now_is_asked_as_a_call_not_a_change(client, kamla):
    r = client.post(f"/assistant/{kamla.id}/ask", data={"text": "abhi call karo", "lang": "en"}).json()
    assert r["reply"] == "Shall I call Kamla now?"
    assert r["proposals"][0]["before"] == ""          # nothing is crossed out for an action
    hi = client.post(f"/assistant/{kamla.id}/ask", data={"text": "abhi call karo", "lang": "hi"}).json()
    assert hi["reply"] == f"Kya main abhi {kamla.honorific} ko call karoon?"


def test_change_and_call_together_call_comes_last(db, kamla):
    from app.schemas import CareParse
    amlo = _med(kamla, "Amlodipine")
    parsed = CareParse(intent="change", confidence=1, actions=[
        CareAction(kind="ring_now"), CareAction(kind="set_stock", medicine_id=amlo.id, value=30)])
    r = assistant.respond(db, kamla, parsed, "en")
    assert [c["action"]["kind"] for c in r["proposals"]] == ["set_stock", "ring_now"]
    assert r["reply"] == "I'll change Amlodipine stock to 30 tablets, and then call Kamla. Shall I go ahead?"


def test_apply_ring_now_says_calling(client, kamla):
    r = client.post(f"/assistant/{kamla.id}/apply", json={"actions": [{"kind": "ring_now"}], "lang": "en"}).json()
    assert r["reply"] == "Calling Kamla now."
    assert r["undo"] == []
