"""Database engine and session helpers.

For the portfolio MVP we use synchronous SQLAlchemy 2.x with SQLite.
SQLite is simple, durable, zero-setup, and easy to inspect with standard tools.
"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import Base

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _build_engine(database_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, future=True)


def get_engine() -> Engine:
    """Return the process-wide SQLAlchemy engine, creating it on first use."""
    global _engine, _session_factory
    if _engine is None:
        settings = get_settings()
        _engine = _build_engine(settings.database_url)
        _session_factory = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    return _engine


def configure_database(database_url: str) -> Engine:
    """Replace the active database engine (primarily useful in tests)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = _build_engine(database_url)
    _session_factory = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=_engine)
    return _engine


def _ensure_legacy_columns(engine: Engine) -> None:
    """Add `cache_status` to existing SQLite databases created before this column."""
    inspector = inspect(engine)
    if "request_logs" not in inspector.get_table_names():
        return
    columns = {col["name"] for col in inspector.get_columns("request_logs")}
    if "cache_status" not in columns:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "ALTER TABLE request_logs "
                    "ADD COLUMN cache_status VARCHAR(16) NOT NULL DEFAULT 'bypassed'"
                )
            )
            conn.execute(
                text("UPDATE request_logs SET cache_status = 'hit' WHERE cache_hit = 1")
            )


def init_db() -> None:
    """Create database tables if they do not already exist."""
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    _ensure_legacy_columns(engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    session = _session_factory()
    try:
        yield session
    finally:
        session.close()
