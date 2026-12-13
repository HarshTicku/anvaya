import os
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["GEMINI_API_KEY"] = ""
os.environ["SARVAM_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
# tests must not depend on the developer's .env provider switch: pin the defaults
os.environ["STT_PROVIDERS"] = "sarvam,openai,gemini"
os.environ["TTS_PROVIDERS"] = "sarvam,gemini,openai"
os.environ["LLM_PROVIDERS"] = "openai,gemini"
os.environ["WELLBEING_EVERY_CALL"] = "false"
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db


def pytest_configure(config):
    config.addinivalue_line("markers", "real_nlu: use the real LLM chain (mocked providers) instead of the offline fake")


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


def evenings_only(db, patient):
    """A patient with no morning call, so sleep and appetite are asked in the evening."""
    for m in patient.medicines:
        m.times = [t for t in (m.times or []) if t != "morning"]
    db.commit()
