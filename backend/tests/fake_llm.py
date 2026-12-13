"""Tests use the app's offline keyword classifier in place of paid LLMs (see conftest.offline_llm)."""
from app.engine.offline_nlu import *  # noqa: F401,F403
from app.engine.offline_nlu import classify_keywords  # noqa: F401
