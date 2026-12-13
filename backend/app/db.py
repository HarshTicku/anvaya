from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings


class Base(DeclarativeBase):
    pass


def _normalize(url: str) -> str:
    # Supabase/Render hand out postgres:// or postgresql:// URLs; SQLAlchemy needs the psycopg driver name
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATABASE_URL = _normalize(settings.database_url)
_kw = {}
if DATABASE_URL.startswith("postgresql") and "@db:" not in DATABASE_URL and "localhost" not in DATABASE_URL:
    # hosted Postgres (Supabase): TLS on, and no prepared statements so the PgBouncer/Supavisor pooler is happy
    _kw = {"connect_args": {"sslmode": "require", "prepare_threshold": None}, "pool_size": 5, "max_overflow": 5}
if settings.database_url.startswith("sqlite"):
    _kw = {"connect_args": {"check_same_thread": False}}
    if settings.database_url == "sqlite://":
        _kw["poolclass"] = StaticPool
engine = create_engine(DATABASE_URL, pool_pre_ping=True, **_kw)
from app.services import timing as _timing  # noqa: E402

_timing.install_db()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    from app import models  # noqa: F401
    Base.metadata.create_all(engine)
    _add_missing_columns()


def _add_missing_columns() -> None:
    """create_all never alters existing tables: add columns new models gained (live Supabase has the old tables)."""
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name not in have:
                    ddl = col.type.compile(dialect=engine.dialect)
                    conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl}'))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
