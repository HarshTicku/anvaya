import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import SessionLocal, init_db
from app.routers import alerts, assistant, calls, health, languages, live, patients, reports, tts_files, twilio, twilio_stream


def _app_logging() -> None:
    """uvicorn configures only its own loggers: show Anvaya's INFO lines (turn timings, placed calls, deliveries)."""
    log = logging.getLogger("anvaya")
    if not log.handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter("%(levelname)s:     %(name)s %(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
        log.propagate = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    _app_logging()
    from app.services import notify
    notify.register()  # alerts committed anywhere are delivered to the family
    init_db()
    from app.seed import seed
    with SessionLocal() as db:
        seed(db)
    try:
        from app.db import engine
        notify.requeue_undelivered(engine)  # red-flag alerts queued in memory before a restart
    except Exception:  # noqa: BLE001
        logging.getLogger("anvaya").exception("re-queueing undelivered alerts failed")
    from app.services import warmup
    warmup.start()
    from app.services import scheduler_loop
    scheduler_loop.start(app)
    yield
    scheduler_loop.stop()


app = FastAPI(title="Anvaya API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins, allow_origin_regex=settings.cors_origin_regex, allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)
app.include_router(health.router)
app.include_router(languages.router)
app.include_router(patients.router)
app.include_router(alerts.router)
app.include_router(calls.router)
app.include_router(reports.router)
app.include_router(live.router)
app.include_router(twilio.router)
app.include_router(twilio_stream.router)
app.include_router(tts_files.router)
app.include_router(assistant.router)
