"""Each language lives in app/locales/<code>.yaml, and adding one needs no code."""
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from string import Formatter

import pytest
import yaml

from app import locales
from app.engine import keywords as kw

BACKEND = Path(__file__).parents[1]
BASE = locales.ALL[locales.BASE]


def _fields(text):
    return {name for _, name, _, _ in Formatter().parse(text) if name}


@pytest.mark.parametrize("code", list(locales.ALL))
def test_every_language_has_every_line_and_word(code):
    doc = locales.ALL[code]
    assert set(doc["lines"]) == set(BASE["lines"])
    for key, (text, gloss) in doc["lines"].items():
        assert text and gloss, key
        assert _fields(text) <= _fields(" ".join(BASE["lines"][key])) | {"honorific", "look", "brand"}, key
    for table in ("slot", "relation", "status", "symptom"):
        assert set(doc["words"][table]) == set(BASE["words"][table]), table
    assert doc["acks"] and all(doc[k] for k in ("name", "native", "bcp47", "stt_script", "stt_mode", "family_marker"))


@pytest.mark.parametrize("code", list(locales.ALL))
def test_every_language_brings_its_own_emergency_words(code):
    assert set(locales.ALL[code]["vocab"]["red_flags"]) >= {"chest_pain", "breathlessness", "fainting"}


def test_yes_and_no_stay_words():
    assert "no" in kw.locales.words("no") and "yes" in kw.locales.words("yes")


def test_languages_endpoint(client):
    got = {x["code"]: x for x in client.get("/languages").json()}
    assert list(got) == list(locales.ALL)
    assert got["mr"]["bcp47"] == "mr-IN" and got["mr"]["voice_fallback"] == "hi"
    assert got["hi"]["assistant"]["label"] == "हिंदी" and got["ta"]["assistant"] is None


def test_a_new_language_needs_only_its_yaml_file(tmp_path):
    """Copy the app, drop in a made-up Bengali file, and hold a call and an emergency check in it."""
    shutil.copytree(BACKEND / "app", tmp_path / "app", ignore=shutil.ignore_patterns("__pycache__"))
    doc = yaml.safe_load((tmp_path / "app/locales/en.yaml").read_text(encoding="utf-8"))
    doc.update(code="bn", order=9, name="Bengali", native="বাংলা", bcp47="bn-IN", stt_script="native",
               family_marker="জানাব", time={"format": "{slot} {time} টায়", "morning": "সকাল", "evening": "সন্ধ্যা"})
    doc["lines"] = {k: [f"বাংলা {k} {text}", en] for k, (text, en) in doc["lines"].items()}
    doc["vocab"] = {"red_flags": {"chest_pain": ["বুকে ব্যথা"]}, "yes": ["হ্যাঁ"], "taken": ["খেয়েছি"]}
    doc.pop("assistant")
    (tmp_path / "app/locales/bn.yaml").write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    script = textwrap.dedent("""
        from fastapi.testclient import TestClient
        from app import locales
        from app.db import Base, SessionLocal, engine
        from app.engine import keywords as kw
        from app.engine.call_engine import CallEngine
        from app.main import app
        from app.models import Call, Patient
        from app.providers import gemini, openai_api, sarvam
        from app.seed import seed

        Base.metadata.create_all(engine)
        db = SessionLocal()
        seed(db)
        client = TestClient(app)
        pid = db.query(Patient).filter_by(language="hi").first().id
        assert client.patch(f"/patients/{pid}", json={"language": "bn"}).status_code == 200
        med = client.get(f"/patients/{pid}").json()["medicines"][0]
        assert client.patch(f"/medicines/{med['id']}", json={"looks": {"bn": "সাদা গোল বড়ি"}}).json()["looks"]["bn"] == "সাদা গোল বড়ি"
        db.expire_all()
        call = Call(patient_id=pid, direction="outbound", slot="evening", status="ringing", attempt=1, state={}, transcript=[])
        db.add(call); db.commit()
        anvaya = CallEngine(db, call)
        assert anvaya.start().line.startswith("বাংলা greeting_outbound")
        assert "সাদা গোল বড়ি" in anvaya.handle("হ্যাঁ").line
        assert kw.detect_red_flags("আমার বুকে ব্যথা") == ["chest_pain"]
        assert sarvam.BCP47["bn"] == "bn-IN" and "Bengali in Bengali script" in gemini._scripts()
        assert openai_api.LANG_NAMES["bn"] == "Bengali"
        assert [x["code"] for x in client.get("/languages").json()][-1] == "bn"
        print("OK")
    """)
    env = {"DATABASE_URL": f"sqlite:///{tmp_path}/t.db", "PATH": "/usr/bin:/bin", "AUDIO_DIR": str(tmp_path / "audio"),
           "OPENAI_API_KEY": "", "GEMINI_API_KEY": "", "SARVAM_API_KEY": "", "LLM_PROVIDERS": "none"}
    run = subprocess.run([sys.executable, "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0 and "OK" in run.stdout, run.stderr[-3000:]
