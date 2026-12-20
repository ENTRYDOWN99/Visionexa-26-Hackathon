"""Unit tests for SQLite ORM schema, WAL mode, and foreign key cascades."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    ChatLog,
    Checklist,
    ChecklistItem,
    ChecklistTemplate,
    ChecklistTemplateItem,
    Chunk,
    Document,
    FaqEntry,
    SavedRecommendation,
    Scholarship,
    StudentProfile,
    Ticket,
    TicketEvent,
)
from app.db.session import create_db_engine, init_db


EXPECTED_TABLES = {
    "documents",
    "chunks",
    "tickets",
    "ticket_events",
    "scholarships",
    "student_profiles",
    "saved_recommendations",
    "faq_entries",
    "checklist_templates",
    "checklist_template_items",
    "checklists",
    "checklist_items",
    "chat_logs",
}


def test_all_tables_created_and_wal_enabled(tmp_path: Path) -> None:
    db_file = tmp_path / "test_app.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        init_db(engine)
        table_names = set(inspect(engine).get_table_names())
        assert EXPECTED_TABLES.issubset(table_names)

        with engine.connect() as conn:
            journal_mode = conn.execute(text("PRAGMA journal_mode;")).scalar()
            foreign_keys = conn.execute(text("PRAGMA foreign_keys;")).scalar()
            assert str(journal_mode).lower() == "wal"
            assert foreign_keys == 1
    finally:
        engine.dispose()


def test_document_delete_cascades_to_chunks(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'cascade.db').as_posix()}")
    try:
        init_db(engine)
        with Session(engine) as session:
            doc = Document(
                doc_id="doc1",
                filename="handbook.pdf",
                category="general",
                version=1,
                status="active",
                chunk_count=1,
                content_hash="a" * 64,
            )
            chunk = Chunk(
                chunk_id="doc1:v1:0",
                doc_id="doc1",
                version=1,
                page=1,
                chunk_index=0,
                text="Sample institutional rule.",
                flagged=False,
            )
            session.add_all([doc, chunk])
            session.commit()

            session.delete(doc)
            session.commit()

            assert session.get(Chunk, "doc1:v1:0") is None
    finally:
        engine.dispose()


def test_check_constraints_reject_invalid_enums(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'checks.db').as_posix()}")
    try:
        init_db(engine)
        with Session(engine) as session:
            bad_doc = Document(
                doc_id="doc-bad",
                filename="bad.pdf",
                category="unknown_category",
                version=1,
                status="active",
                chunk_count=0,
                content_hash="b" * 64,
            )
            session.add(bad_doc)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

            bad_ticket = Ticket(
                ticket_id="t1",
                public_code="TKT-AAAA-BBBB",
                language="en",
                question="Help",
                reason="invalid_reason",
                status="open",
            )
            session.add(bad_ticket)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        engine.dispose()


def test_related_models_round_trip(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'roundtrip.db').as_posix()}")
    try:
        init_db(engine)
        with Session(engine) as session:
            student = StudentProfile(
                student_id="stu1",
                access_code_hash="c" * 64,
                language="en",
                interests='["engineering"]',
            )
            scholarship = Scholarship(
                scholarship_id="sch1",
                name="Merit Grant",
                verified_by=None,
                is_active=True,
            )
            saved = SavedRecommendation(
                student_id="stu1",
                scholarship_id="sch1",
                status="saved",
            )
            ticket = Ticket(
                ticket_id="t1",
                public_code="TKT-XXXX-YYYY",
                student_id="stu1",
                language="en",
                question="When is the fee deadline?",
                reason="low_confidence",
                status="open",
            )
            event = TicketEvent(
                event_id="e1",
                ticket_id="t1",
                actor_role="system",
                event_type="created",
                body="Ticket created.",
            )
            faq = FaqEntry(
                faq_id="faq1",
                language="hi",
                question="फीस कब जमा करनी है?",
                answer_simple="कृपया कार्यालय से पुष्टि करें।",
                verified_by="staff1",
                is_active=True,
            )
            tmpl = ChecklistTemplate(template_id="tpl1", topic="admission", title="Admission")
            tmpl_item = ChecklistTemplateItem(
                item_id="tpli1",
                template_id="tpl1",
                position=1,
                task="Submit marksheet",
                required_doc="10th & 12th Marksheet",
            )
            cl = Checklist(checklist_id="cl1", student_id="stu1", topic="admission", title="My Admission")
            cl_item = ChecklistItem(
                item_id="cli1",
                checklist_id="cl1",
                position=1,
                task="Submit marksheet",
                required_doc="10th & 12th Marksheet",
                done=False,
            )
            log = ChatLog(
                log_id="log1",
                session_id="sess1",
                question_redacted="When is the fee deadline?",
                profile="lite",
                answerable=False,
                feedback=None,
            )
            session.add_all(
                [
                    student,
                    scholarship,
                    saved,
                    ticket,
                    event,
                    faq,
                    tmpl,
                    tmpl_item,
                    cl,
                    cl_item,
                    log,
                ]
            )
            session.commit()

            assert session.get(TicketEvent, "e1") is not None
            assert session.get(FaqEntry, "faq1").language == "hi"
            assert session.get(ChatLog, "log1").feedback is None
    finally:
        engine.dispose()


def test_upgrade_from_old_schema_sqlite_db_preserves_rows(tmp_path: Path) -> None:
    """Create a legacy Milestone-1 SQLite schema without new columns/tables and upgrade safely."""
    import sqlite3

    from app.db.session import migrate_sqlite_schema

    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_file))
    try:
        conn.executescript(
            """
            CREATE TABLE documents (
                doc_id VARCHAR(64) PRIMARY KEY,
                filename VARCHAR(512) NOT NULL,
                category VARCHAR(32) NOT NULL,
                version INTEGER NOT NULL,
                status VARCHAR(16) NOT NULL,
                chunk_count INTEGER NOT NULL,
                content_hash VARCHAR(64) NOT NULL,
                uploaded_by VARCHAR(128) NOT NULL,
                uploaded_at VARCHAR(40) NOT NULL,
                updated_at VARCHAR(40) NOT NULL,
                CONSTRAINT ck_documents_status CHECK (status IN ('active','archived'))
            );
            INSERT INTO documents VALUES ('old1','legacy.pdf','general',1,'active',1,'abc','admin','2026-01-01','2026-01-01');
            CREATE TABLE chunks (
                chunk_id VARCHAR(128) PRIMARY KEY,
                doc_id VARCHAR(64) NOT NULL,
                version INTEGER NOT NULL,
                page INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                text TEXT NOT NULL,
                flagged BOOLEAN NOT NULL
            );
            INSERT INTO chunks VALUES ('old1:v1:0','old1',1,1,0,'Legacy text',0);
            CREATE TABLE scholarships (
                scholarship_id VARCHAR(64) PRIMARY KEY,
                name VARCHAR(256) NOT NULL,
                provider VARCHAR(256) NOT NULL,
                description TEXT NOT NULL,
                degree_levels TEXT NOT NULL,
                categories TEXT NOT NULL,
                states TEXT NOT NULL,
                max_family_income FLOAT,
                min_marks_pct FLOAT,
                deadline VARCHAR(40),
                apply_url VARCHAR(1024) NOT NULL,
                source_doc_id VARCHAR(64),
                source_page INTEGER,
                verified_by VARCHAR(128),
                verified_at VARCHAR(40),
                is_active BOOLEAN NOT NULL
            );
            """
        )
        conn.commit()
    finally:
        conn.close()

    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        applied = migrate_sqlite_schema(engine)
        assert "documents.published_at" in applied
        assert "documents.ck_documents_status" in applied
        assert "chunks.content_hash" in applied
        assert "chunks.embed_model" in applied
        assert "scholarships.needs_reverification" in applied

        init_db(engine)
        tables = set(inspect(engine).get_table_names())
        assert {"document_versions", "ingest_jobs", "audit_logs", "users"}.issubset(tables)

        with Session(engine) as session:
            doc = session.get(Document, "old1")
            assert doc is not None and doc.filename == "legacy.pdf"
            ch = session.get(Chunk, "old1:v1:0")
            assert ch is not None and ch.text == "Legacy text"
            # Verify inserting status='draft' now succeeds after CHECK constraint rebuild.
            session.add(
                Document(
                    doc_id="new_draft",
                    filename="draft.pdf",
                    category="general",
                    version=0,
                    status="draft",
                    chunk_count=0,
                    content_hash="d" * 64,
                )
            )
            session.commit()
            assert session.get(Document, "new_draft").status == "draft"
    finally:
        engine.dispose()
