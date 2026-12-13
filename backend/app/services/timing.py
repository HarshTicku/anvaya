"""Per-turn timing: where a turn's time goes (speech-to-text, understanding, voice, database, each AI call).
Collected in a context variable, so it is per request/thread and costs nothing when no turn is being timed."""
import contextvars
import time
from contextlib import contextmanager

from sqlalchemy import event
from sqlalchemy.engine import Engine

_cur: contextvars.ContextVar[dict | None] = contextvars.ContextVar("turn_timing", default=None)


def start() -> dict:
    t = {"db_ms": 0, "db_n": 0, "calls": []}
    _cur.set(t)
    return t


def stop() -> None:
    _cur.set(None)


def add(key: str, ms: float) -> None:
    t = _cur.get()
    if t is not None:
        t[key] = t.get(key, 0) + int(ms)


@contextmanager
def call(label: str):
    """Time one outside call (an AI provider request); recorded as "label=ms" in order."""
    t0 = time.perf_counter()
    try:
        yield
    finally:
        t = _cur.get()
        if t is not None:
            t["calls"].append(f"{label}={int((time.perf_counter() - t0) * 1000)}")


def install_db(engine=Engine) -> None:
    """Default: every engine (the app's and the tests' own)."""
    @event.listens_for(engine, "before_cursor_execute")
    def _before(conn, cursor, statement, params, context, executemany):
        conn.info.setdefault("_t0", []).append(time.perf_counter())

    @event.listens_for(engine, "after_cursor_execute")
    def _after(conn, cursor, statement, params, context, executemany):
        t0 = conn.info["_t0"].pop()
        t = _cur.get()
        if t is not None:
            t["db_ms"] += int((time.perf_counter() - t0) * 1000)
            t["db_n"] += 1
