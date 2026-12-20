"""SQLite engine and session management (WAL mode, foreign keys enforced)."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import BACKEND_DIR, Settings, get_settings
from app.db.models import Base


def _resolve_sqlite_url(database_url: str) -> str:
    """Resolve relative SQLite paths against ``backend/`` and create parent directories."""
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return database_url

    raw_path = database_url[len(prefix) :]
    if raw_path in (":memory:", ""):
        return database_url

    path = Path(raw_path)
    if not path.is_absolute():
        path = (BACKEND_DIR / path).resolve()

    path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{path.as_posix()}"


def _configure_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    """Enable WAL journal mode, foreign key enforcement, and a busy timeout."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=5000;")
    finally:
        cursor.close()


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy engine for SQLite."""
    url = _resolve_sqlite_url(database_url or get_settings().database_url)
    is_sqlite = url.startswith("sqlite:")

    connect_args = {"check_same_thread": False} if is_sqlite else {}
    engine = create_engine(url, connect_args=connect_args, future=True)

    if is_sqlite:
        event.listen(engine, "connect", _configure_sqlite_pragmas)

    return engine


def init_db(engine: Engine) -> None:
    """Create all ORM tables if they do not already exist."""
    Base.metadata.create_all(bind=engine)


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine(settings: Settings | None = None) -> Engine:
    """Return the process-wide SQLAlchemy engine, creating it on first use."""
    global _engine
    if _engine is None:
        url = settings.database_url if settings is not None else get_settings().database_url
        _engine = create_db_engine(url)
    return _engine


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """Return a sessionmaker bound to the provided or default engine."""
    global _session_factory
    if engine is not None:
        return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """Yield a database session and ensure it is closed afterwards."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def reset_db_state() -> None:
    """Dispose cached engine/sessionmaker (intended for tests and clean shutdown)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
