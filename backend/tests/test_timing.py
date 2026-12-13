from app.models import Patient
from app.seed import seed


def test_turn_reports_where_its_time_went(client, db):
    seed(db)
    p = db.query(Patient).filter_by(name="Lakshmi Iyer").one()
    cid = client.post("/calls", json={"patient_id": p.id, "direction": "outbound"}).json()
    cid = cid.get("call_id", cid.get("id"))
    first = client.post(f"/calls/{cid}/accept").json()["turn"]
    assert first["timings"]["total"] >= 0 and first["timings"]["db_n"] > 0
    t = client.post(f"/calls/{cid}/turn", data={"text": "haan"}).json()
    tm = t["timings"]
    for k in ("stt", "understand", "tts", "total", "db_ms", "db_n", "calls"):
        assert k in tm
    assert tm["db_n"] > 0 and isinstance(tm["calls"], list)
