"""Unit tests for the unified RAG pipeline, escalation triggers, logging, and verification."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.ingest import ingest_pdf
from app.core.rag import (
    answer,
    build_where_filter,
    record_feedback,
    verify_cited_chunk_ids,
    verify_generated_answer,
)
from app.core.safety import InputValidationError
from app.core.vectorstore import init_vector_store
from app.db.models import ChatLog
from app.db.session import create_db_engine, init_db
from tests.unit.test_ingest import _FakeEmbedder, _build_pdf_bytes


def _setup_rag(tmp_path: Path, **cfg_overrides):
    defaults = {
        "_env_file": None,
        "database_url": f"sqlite:///{(tmp_path / 'rag.db').as_posix()}",
        "chroma_path": str(tmp_path / "chroma"),
        "embed_model": "fake-test-model",
        "embed_dim": 64,
        "max_distance": 0.65,
        "emergency_contact": "Campus Helpline 1800-000-111 / counseling@college.edu",
    }
    defaults.update(cfg_overrides)
    cfg = Settings(**defaults)
    engine = create_db_engine(cfg.database_url)
    init_db(engine)
    store = init_vector_store(settings=cfg)
    embedder = _FakeEmbedder(dim=64)
    uploads = tmp_path / "uploads"

    pdf_bytes = _build_pdf_bytes(
        [
            "Scheme of Examination\n40 percent Internal Assessment and 60 percent External Examination. Standards of Passing: 40 percent.",
            "Title of Paper: Python Programming\nSemester III Major Theory. 2 credits, 30 hours, 50 marks allotted.",
        ],
        title="Syllabus",
    )
    with Session(engine) as session:
        res = ingest_pdf(
            pdf_bytes=pdf_bytes,
            filename="syllabus.pdf",
            category="general",
            language="en",
            session=session,
            vectorstore=store,
            embedder=embedder,
            settings=cfg,
            uploads_dir=uploads,
        )
    return cfg, engine, store, embedder, res.doc_id


def test_in_scope_lite_returns_original_text_and_logs_redacted_pii(tmp_path: Path) -> None:
    cfg, engine, store, embedder, _ = _setup_rag(tmp_path)
    try:
        with Session(engine) as session:
            resp = answer(
                "Python Programming Semester III 50 marks email me test@example.com phone 9876543210",
                ui_language="en",
                category="general",
                session=session,
                vectorstore=store,
                embedder=embedder,
                settings=cfg,
                session_id="sess-1",
            )
            assert resp.answerable is True
            assert resp.needs_human is False
            assert resp.mode == "extractive"
            assert resp.profile == "lite"
            assert resp.passages
            assert resp.passages[0].filename == "syllabus.pdf"
            assert resp.passages[0].page == 2
            assert resp.passages[0].label == "Original text"

            log_row = session.get(ChatLog, resp.log_id)
            assert log_row is not None
            assert log_row.answerable is True
            assert "test@example.com" not in log_row.question_redacted
            assert "9876543210" not in log_row.question_redacted
            assert "[REDACTED_EMAIL]" in log_row.question_redacted
            assert "[REDACTED_PHONE]" in log_row.question_redacted
            assert json.loads(log_row.chunk_ids_json)

            assert record_feedback(resp.log_id, "up", session=session) is True
            assert session.get(ChatLog, resp.log_id).feedback == "up"
            with pytest.raises(InputValidationError):
                record_feedback(resp.log_id, "maybe", session=session)
    finally:
        store.close()
        engine.dispose()


def test_out_of_scope_question_is_unanswerable_and_offers_ticket(tmp_path: Path) -> None:
    cfg, engine, store, embedder, _ = _setup_rag(tmp_path, max_distance=0.25)
    try:
        with Session(engine) as session:
            resp = answer(
                "xyzzy quantum banana astrophysics volcano spacecraft",
                ui_language="en",
                session=session,
                vectorstore=store,
                embedder=embedder,
                settings=cfg,
            )
            assert resp.answerable is False
            assert resp.needs_human is True
            assert resp.escalation_reason == "low_confidence"
            assert resp.mode == "escalation"
            assert resp.sources == []
            assert resp.passages == []
            assert "Talk to staff" in (resp.answer or "")

            log_row = session.get(ChatLog, resp.log_id)
            assert log_row is not None
            assert log_row.answerable is False
    finally:
        store.close()
        engine.dispose()


def test_sensitive_keyword_escalates_and_shows_emergency_contact(tmp_path: Path) -> None:
    cfg, engine, store, embedder, _ = _setup_rag(tmp_path)
    try:
        with Session(engine) as session:
            resp = answer(
                "Someone is doing ragging in the hostel corridor",
                ui_language="en",
                session=session,
                vectorstore=store,
                embedder=embedder,
                settings=cfg,
            )
            assert resp.answerable is False
            assert resp.needs_human is True
            assert resp.escalation_reason == "sensitive"
            assert "ragging" in resp.sensitive_categories
            assert resp.emergency_contact == cfg.emergency_contact
            assert cfg.emergency_contact in (resp.answer or "")
            assert resp.sources == []
    finally:
        store.close()
        engine.dispose()


def test_unretrieved_chunk_id_is_rejected() -> None:
    retrieved = {
        "doc1:v1:0": {"document": "Passing marks are 40% in each examination."},
    }
    valid, rejected = verify_cited_chunk_ids(
        ["doc1:v1:0", "hallucinated:v9:99"],
        set(retrieved.keys()),
    )
    assert valid == ["doc1:v1:0"]
    assert rejected == ["hallucinated:v9:99"]

    ver = verify_generated_answer(
        "Passing marks are 40%.",
        ["doc1:v1:0", "hallucinated:v9:99"],
        retrieved,
    )
    assert ver.ok is False
    assert "hallucinated:v9:99" in ver.rejected_chunk_ids


def test_ungrounded_number_is_rejected_and_grounded_number_passes() -> None:
    retrieved = {
        "doc1:v1:0": {"document": "Internal assessment is 40% and External is 60%."},
    }
    bad = verify_generated_answer(
        "Internal assessment is 50% and External is 60%.",
        ["doc1:v1:0"],
        retrieved,
    )
    assert bad.ok is False
    assert "50" in bad.ungrounded_numbers

    good = verify_generated_answer(
        "Internal assessment is 40% and External is 60%.",
        ["doc1:v1:0"],
        retrieved,
    )
    assert good.ok is True
    assert good.valid_chunk_ids == ("doc1:v1:0",)


def test_allow_listed_where_filter_rejects_invalid_category() -> None:
    assert build_where_filter(None) is None
    assert build_where_filter("all") is None
    assert build_where_filter("scholarship") == {"category": "scholarship"}
    with pytest.raises(InputValidationError):
        build_where_filter('{"$ne": "general"}')
    with pytest.raises(InputValidationError):
        build_where_filter("not_a_real_category")
