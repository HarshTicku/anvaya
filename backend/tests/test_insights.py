"""Pill-count cross-check (the self-report risk) and the insights shown to family and doctor."""
from datetime import datetime, time, timedelta

import pytest

from app import clock
from app.models import Alert, Call, DoseEvent, Medicine, Patient, StockCheck, Symptom
from app.seed import seed
from app.services import insights, report, stock
from tests.test_engine import new_call, run


@pytest.fixture
def kamla(db):
    seed(db)
    return db.query(Patient).filter_by(name="Kamla Sharma").one()


@pytest.fixture
def lakshmi(db):
    seed(db)
    return db.query(Patient).filter_by(name="Lakshmi Iyer").one()


def med(db, p, brand):
    return db.query(Medicine).filter_by(patient_id=p.id, brand=brand).one()


def kinds(items):
    return [i["kind"] for i in items]


# --- the rule ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("expected,reported,result", [
    (10, 10, None), (10, 12, None), (10, 8, None),          # within 2: a dropped pill or a miscount
    (10, 13, "more_left"), (4, 10, "more_left"),
    (10, 7, "fewer_left"), (40, 20, "fewer_left"),
])
def test_count_mismatch(expected, reported, result):
    assert stock.count_mismatch(expected, reported) == result


# --- in the call ---------------------------------------------------------------------------------------
STOCK_RUN = ["haan bolo", "haan le li", "haan le li", "haan le li", "theek", "theek"]


def test_matching_count_is_recorded_without_alert(db, kamla):
    call = new_call(db, kamla)
    # Amlodipine: seeded stock 4, taken this morning -> 3 expected
    run(db, call, STOCK_RUN + ["teen", "haan"])
    c = db.query(StockCheck).filter_by(call_id=call.id).one()
    assert (c.expected, c.reported) == (3, 3)
    assert db.query(Alert).filter_by(call_id=call.id, type="pill_count").count() == 0
    assert med(db, kamla, "Amlodipine").stock == 3


def test_more_pills_left_than_reported_doses_explain_tells_family_only(db, kamla):
    call = new_call(db, kamla)
    turns = run(db, call, STOCK_RUN + ["das", "haan"])
    c = db.query(StockCheck).filter_by(call_id=call.id).one()
    assert (c.expected, c.reported) == (3, 10)
    a = db.query(Alert).filter_by(call_id=call.id, type="pill_count").one()
    assert a.priority == "normal" and "10 left, but 3 expected" in a.message
    assert med(db, kamla, "Amlodipine").stock == 10                 # the spoken count wins
    # Anvaya never questions the patient about it
    assert not any("expected" in t.line or "kam" in t.line.split() for t in turns)


def test_corrected_number_records_only_the_confirmed_count(db, kamla):
    call = new_call(db, kamla)
    run(db, call, STOCK_RUN + ["das", "nahi", "teen", "haan"])
    checks = db.query(StockCheck).filter_by(call_id=call.id).all()
    assert [(c.expected, c.reported) for c in checks] == [(3, 3)]


# --- insights ------------------------------------------------------------------------------------------
def test_seeded_kamla_insights(db, kamla):
    items = insights.build(db, kamla.id)
    side = next(i for i in items if i["kind"] == "side_effect_misses")
    assert side["title"] == "Amlodipine skipped 3 times because of dizziness"
    assert "does not diagnose" in side["detail"] and len(side["evidence"]) == 3
    pill = next(i for i in items if i["kind"] == "pill_count")
    assert pill["title"].startswith("Metformin") and "44 left, but 38 expected" in pill["detail"]
    # dizziness is already explained by the side-effect insight: not repeated as a recurring symptom
    assert not any(i["kind"] == "recurring_symptom" and "Dizziness" in i["title"] for i in items)
    assert all(i["level"] in ("watch", "info") for i in items)
    levels = [i["level"] for i in items]
    assert levels == sorted(levels, key=lambda l: 0 if l == "watch" else 1)


def test_seeded_lakshmi_has_no_side_effect_or_pill_insight(db, lakshmi):
    assert not {"side_effect_misses", "pill_count"} & set(kinds(insights.build(db, lakshmi.id)))


def _clear_history(db, p):
    db.query(DoseEvent).filter_by(patient_id=p.id).delete()
    db.query(Symptom).filter_by(patient_id=p.id).delete()
    db.query(StockCheck).filter_by(patient_id=p.id).delete()
    db.commit()


def _dose(db, p, m, days_ago, status, slot="morning", reason=None):
    db.add(DoseEvent(patient_id=p.id, medicine_id=m.id, date=clock.now().date() - timedelta(days=days_ago),
                     slot=slot, status=status, reason=reason))


def test_recurring_symptom_without_side_effect_miss(db, kamla):
    _clear_history(db, kamla)
    for d in (1, 2, 4):
        db.add(Symptom(patient_id=kamla.id, name="poor_sleep", kind="wellbeing",
                       created_at=datetime.combine(clock.now().date() - timedelta(days=d), time(8, 3))))
    db.add(Symptom(patient_id=kamla.id, name="poor_sleep", kind="wellbeing",            # outside the week
                   created_at=datetime.combine(clock.now().date() - timedelta(days=10), time(8, 3))))
    db.commit()
    items = insights.build(db, kamla.id)
    assert any(i["title"] == "Poor sleep on 3 of the last 7 days" for i in items)


def test_adherence_drop(db, kamla):
    _clear_history(db, kamla)
    m = med(db, kamla, "Thyroxine")
    for d in range(8, 15):
        _dose(db, kamla, m, d, "taken")
    for d in range(1, 8):
        _dose(db, kamla, m, d, "taken" if d % 2 else "missed", reason="forgot")   # days 1-6: 3 of 6 taken
    db.commit()
    drop = next(i for i in insights.build(db, kamla.id) if i["kind"] == "adherence_drop")
    assert drop["title"] == "Doses taken fell from 100% to 50% this week"


def test_slot_pattern_needs_two_slots_and_three_misses(db, kamla):
    _clear_history(db, kamla)
    m = med(db, kamla, "Metformin")                                   # morning and evening
    for d in (1, 3, 5):
        _dose(db, kamla, m, d, "missed", slot="evening", reason="forgot")
    _dose(db, kamla, m, 2, "taken", slot="morning")
    db.commit()
    slot = next(i for i in insights.build(db, kamla.id) if i["kind"] == "slot_pattern")
    assert slot["title"] == "Evening doses are missed most often" and slot["level"] == "info"
    assert slot["detail"].startswith("3 of 3 evening doses missed in the last 14 days, against 0 of 1 morning doses")


def test_slot_pattern_compares_rates_not_counts(db, kamla):
    """Morning holds three medicines, evening one: more morning misses alone is not a pattern."""
    _clear_history(db, kamla)
    morning = [med(db, kamla, b) for b in ("Metformin", "Amlodipine", "Thyroxine")]
    for d in range(1, 11):
        for m in morning:
            _dose(db, kamla, m, d, "missed" if (d, m.brand) in {(2, "Amlodipine"), (5, "Thyroxine"), (8, "Metformin")}
                  else "taken", reason="forgot")
        _dose(db, kamla, morning[0], d, "missed" if d == 4 else "taken", slot="evening", reason="forgot")
    db.commit()
    # 3 of 30 morning (10%) vs 1 of 10 evening (10%): same rate, no insight
    assert "slot_pattern" not in kinds(insights.build(db, kamla.id))


def test_unanswered_calls(db, kamla):
    for d in (1, 2):
        db.add(Call(patient_id=kamla.id, direction="outbound", slot="morning", status="missed", outcome="no_answer",
                    scheduled_at=datetime.combine(clock.now().date() - timedelta(days=d), time(8, 0)),
                    attempt=3, state={}, transcript=[]))
    db.commit()
    assert "unanswered_calls" in kinds(insights.build(db, kamla.id))


def test_unclear_answers(db, kamla):
    _clear_history(db, kamla)
    m = med(db, kamla, "Thyroxine")
    for d in (1, 2, 3):
        _dose(db, kamla, m, d, "unclear")
    db.commit()
    assert "unclear_answers" in kinds(insights.build(db, kamla.id))


def test_todays_pending_dose_is_not_counted(db, kamla):
    _clear_history(db, kamla)
    m = med(db, kamla, "Metformin")
    for d in (1, 2):
        _dose(db, kamla, m, d, "missed", slot="evening", reason="forgot")
    _dose(db, kamla, m, 0, "pending", slot="evening")
    db.commit()
    assert "slot_pattern" not in kinds(insights.build(db, kamla.id))   # only 2 real misses


# --- report and API ------------------------------------------------------------------------------------
def test_report_carries_insights_and_pill_counts(db, kamla):
    r = report.build(db, kamla.id, 30)
    assert "side_effect_misses" in kinds(r["insights"])
    assert r["pill_counts"][0] == {"date": r["pill_counts"][0]["date"], "brand": "Metformin", "expected": 38,
                                   "reported": 44, "mismatch": "more_left"}


def test_insights_endpoint(client, db, kamla):
    r = client.get(f"/patients/{kamla.id}/insights")
    assert r.status_code == 200 and "pill_count" in kinds(r.json())
    assert client.get("/patients/9999/insights").status_code == 404
