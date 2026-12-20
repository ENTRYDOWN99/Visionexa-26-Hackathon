"""SQLite engine and session management (WAL mode, foreign keys enforced)."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, inspect, text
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


# Additive column migrations for upgrading older SQLite databases safely.
_ADDITIVE_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("documents", "published_at", "VARCHAR(40)"),
    ("chunks", "content_hash", "VARCHAR(64) NOT NULL DEFAULT ''"),
    ("chunks", "embed_model", "VARCHAR(128) NOT NULL DEFAULT ''"),
    ("scholarships", "needs_reverification", "BOOLEAN NOT NULL DEFAULT 0"),
    ("faq_entries", "needs_reverification", "BOOLEAN NOT NULL DEFAULT 0"),
    ("checklist_templates", "needs_reverification", "BOOLEAN NOT NULL DEFAULT 0"),
)


def migrate_sqlite_schema(engine: Engine) -> list[str]:
    """Detect older SQLite schemas and safely add missing additive columns.

    Returns a list of applied ``table.column`` migrations (empty if already current).
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    applied: list[str] = []

    with engine.begin() as conn:
        for table_name, col_name, col_ddl in _ADDITIVE_COLUMNS:
            if table_name not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
            if col_name not in existing_cols:
                conn.execute(
                    text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl};")
                )
                applied.append(f"{table_name}.{col_name}")

        # Rebuild legacy `documents` table if its CHECK constraint lacks 'draft'/'failed'.
        if "documents" in existing_tables:
            row = conn.execute(
                text("SELECT sql FROM sqlite_master WHERE type='table' AND name='documents';")
            ).fetchone()
            create_sql = (row[0] or "") if row else ""
            if "ck_documents_status" in create_sql and "'draft'" not in create_sql:
                conn.execute(text("PRAGMA foreign_keys=OFF;"))
                try:
                    conn.execute(
                        text(
                            """
                            CREATE TABLE documents_new (
                                doc_id VARCHAR(64) NOT NULL,
                                filename VARCHAR(512) NOT NULL,
                                category VARCHAR(32) NOT NULL,
                                version INTEGER NOT NULL,
                                status VARCHAR(16) NOT NULL,
                                chunk_count INTEGER NOT NULL,
                                content_hash VARCHAR(64) NOT NULL,
                                uploaded_by VARCHAR(128) NOT NULL,
                                uploaded_at VARCHAR(40) NOT NULL,
                                updated_at VARCHAR(40) NOT NULL,
                                published_at VARCHAR(40),
                                PRIMARY KEY (doc_id),
                                CONSTRAINT ck_documents_category CHECK (category IN ('general','scholarship','procedure','support','resource','faq')),
                                CONSTRAINT ck_documents_status CHECK (status IN ('active','archived','draft','failed'))
                            );
                            """
                        )
                    )
                    conn.execute(
                        text(
                            """
                            INSERT INTO documents_new (
                                doc_id, filename, category, version, status, chunk_count,
                                content_hash, uploaded_by, uploaded_at, updated_at, published_at
                            )
                            SELECT
                                doc_id, filename, category, version, status, chunk_count,
                                content_hash, uploaded_by, uploaded_at, updated_at, published_at
                            FROM documents;
                            """
                        )
                    )
                    conn.execute(text("DROP TABLE documents;"))
                    conn.execute(text("ALTER TABLE documents_new RENAME TO documents;"))
                    conn.execute(
                        text("CREATE INDEX IF NOT EXISTS ix_documents_content_hash ON documents (content_hash);")
                    )
                    applied.append("documents.ck_documents_status")
                finally:
                    conn.execute(text("PRAGMA foreign_keys=ON;"))

    return applied


def init_db(engine: Engine) -> None:
    """Create missing ORM tables and apply safe additive column migrations."""
    migrate_sqlite_schema(engine)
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
