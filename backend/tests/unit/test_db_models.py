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
