import os
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["GEMINI_API_KEY"] = ""
os.environ["GEMINI_LIVE_API_KEY"] = ""   # tests run the default pipeline unless a test switches voice to voice on
os.environ["SARVAM_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
# tests must not depend on the developer's .env provider switch: pin the defaults
os.environ["STT_PROVIDERS"] = "sarvam,openai,gemini"
os.environ["TTS_PROVIDERS"] = "sarvam,gemini,openai"
os.environ["LLM_PROVIDERS"] = "openai,gemini"
# tests must never see real Twilio settings or phone numbers from .env (they would place real calls / WhatsApps)
for _k in ("TWILIO_ACCOUNT_SID", "TWILIO_API_KEY_SID", "TWILIO_API_KEY_SECRET", "TWILIO_AUTH_TOKEN",
           "TWILIO_FROM_NUMBER", "TWILIO_WHATSAPP_FROM", "PUBLIC_API_URL", "DEMO_PATIENT_PHONE",
           "DEMO_CAREGIVER_PHONE"):
    os.environ[_k] = ""
os.environ["TWILIO_FAKE"] = "0"
os.environ["PHONE_BARGE_IN"] = "true"
os.environ["TURN_LOG"] = "0"
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db


def pytest_configure(config):
    config.addinivalue_line("markers", "real_nlu: use the real LLM chain (mocked providers) instead of the offline fake")
    config.addinivalue_line("markers", "followup: keep the \"Kal aapne ... batayi thi. Ab kaisa hai?\" question on")


@pytest.fixture(autouse=True)
def no_followup(request, monkeypatch):
    """The seed has Kamla's dizziness from yesterday, so every seeded call now asks how it is. Flow tests that script
    answers for other questions run without that question; tests marked `followup` (test_live_voice.py) keep it."""
    if request.node.get_closest_marker("followup"):
        return
    from app.engine.call_engine import CallEngine
    monkeypatch.setattr(CallEngine, "_followup_step", lambda self: None)


@pytest.fixture(autouse=True)
def offline_llm(request, monkeypatch):
    """The app understands answers only with LLMs. Tests use an offline keyword stand-in instead of paid APIs."""
    if request.node.get_closest_marker("real_nlu"):
        return
    from app.engine import nlu
    from tests.fake_llm import classify_keywords
    monkeypatch.setattr(nlu, "_understand", lambda text, ctx: classify_keywords(text, ctx))


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    s = Session()
    yield s
    s.close()


@pytest.fixture
def client(db):
    from app.main import app
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
