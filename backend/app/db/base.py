"""Database engine/session setup: a SQLite file by default, Postgres for many users.

Phase 0 of the multi-user roadmap: this module is the one place that knows
how to talk to the database. Everything else (models, auth, admin settings)
imports `SessionLocal`/`get_db` from here rather than creating its own
engine, so connection pooling and the DATABASE_URL are configured once.

Queries and migrations must work on both databases. An empty DATABASE_URL
runs without accounts, sharing and job submission - see support/db_auth.py.
"""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from ..support.globals import database_url, log


class Base(DeclarativeBase):
    """Shared declarative base for all ORM models (see db/models.py)."""


def make_engine(url: str) -> Engine:
    # pool_pre_ping avoids handing out dead connections after a Postgres
    # restart/failover - cheap check, worth it for a long-lived service.
    # The pool must be larger than FastAPI's 40 worker threads: if they all wait for a connection, none is left to
    # finish a request and give one back, and everything hangs until pool_timeout. Below Postgres' default limit of 100.
    engine = create_engine(url, pool_pre_ping=True, pool_size=20, max_overflow=60, future=True)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")  # off by default: ON DELETE CASCADE would do nothing
            connection.execute("PRAGMA busy_timeout=15000")  # wait for another writer instead of failing
            connection.execute("PRAGMA journal_mode=WAL")  # readers don't block the writer

    return engine


_engine = None
SessionLocal: sessionmaker | None = None

if database_url:
    _engine = make_engine(database_url)
    SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
else:
    log.warning(
        "db.base: DATABASE_URL is empty - multi-user features (accounts, "
        "shared model configs/materials, admin settings) are unavailable. "
        "Local model generation still works without it."
    )


def get_engine():
    """Returns the module-level engine, or None if DATABASE_URL is empty."""
    return _engine


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a request-scoped DB session.

    Raises RuntimeError if called with an empty DATABASE_URL - callers
    that need to work without a DB should check
    `db.base.get_engine() is not None` first rather than depending on this.
    """
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL is not configured - cannot open a DB session.")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
