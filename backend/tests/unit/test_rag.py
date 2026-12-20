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
        "confident_distance": 0.65,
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
    cfg, engine, store, embedder, _ = _setup_rag(tmp_path, confident_distance=0.20, max_distance=0.25)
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
    assert build_where_filter(None) == {"state": "active"}
    assert build_where_filter("all") == {"state": "active"}
    assert build_where_filter("scholarship") == {
        "$and": [{"state": "active"}, {"category": "scholarship"}]
    }
    with pytest.raises(InputValidationError):
        build_where_filter('{"$ne": "general"}')
    with pytest.raises(InputValidationError):
        build_where_filter("not_a_real_category")


def test_two_level_distance_policy_confident_uncertain_and_refuse(tmp_path: Path) -> None:
    cfg, engine, store, embedder, _ = _setup_rag(
        tmp_path,
        confident_distance=0.35,
        max_distance=0.80,
    )
    try:
        with Session(engine) as session:
            # 1) High-confidence hit (distance ~0.0 -> <= 0.35)
            exact = answer(
                "Title of Paper Python Programming Semester III Major Theory 2 credits 30 hours 50 marks allotted",
                session=session,
                vectorstore=store,
                embedder=embedder,
                settings=cfg,
            )
            assert exact.answerable is True
            assert exact.confidence == "high"
            assert exact.needs_human is False

            # 2) Uncertain band (force cutoff below top_distance <= max_distance)
            cfg_mid = Settings(
                _env_file=None,
                database_url=cfg.database_url,
                chroma_path=cfg.chroma_path,
                embed_model=cfg.embed_model,
                embed_dim=cfg.embed_dim,
                confident_distance=0.001,
                max_distance=0.95,
            )
            mid = answer(
                "Python syllabus overview",
                session=session,
                vectorstore=store,
                embedder=embedder,
                settings=cfg_mid,
            )
            assert mid.answerable is True
            assert mid.confidence == "low"
            assert mid.needs_human is True
            assert any("not sure" in w.lower() for w in mid.warnings)

            # 3) Above MAX_DISTANCE -> refuse
            cfg_strict = Settings(
                _env_file=None,
                database_url=cfg.database_url,
                chroma_path=cfg.chroma_path,
                embed_model=cfg.embed_model,
                embed_dim=cfg.embed_dim,
                confident_distance=0.001,
                max_distance=0.01,
            )
            refused = answer(
                "unrelated quantum banana volcano",
                session=session,
                vectorstore=store,
                embedder=embedder,
                settings=cfg_strict,
            )
            assert refused.answerable is False
            assert refused.confidence == "none"
            assert refused.needs_human is True
    finally:
        store.close()
        engine.dispose()


class _FakeLLMClient:
    def __init__(self, response_text: str | None = None, error: Exception | None = None) -> None:
        self._response_text = response_text
        self._error = error

    @property
    def backend_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return "gemini-test"

    def generate(self, system_prompt: str, user_prompt: str, timeout_s: int):
        from app.core.llm import LLMResponse

        if self._error is not None:
            raise self._error
        return LLMResponse(text=self._response_text or "", tokens_in=120, tokens_out=35)

    def unload(self) -> None:
        return None


def test_gemini_client_parses_response_and_sends_key_in_header(monkeypatch) -> None:
    import urllib.request

    from app.core.llm import GeminiLLMClient

    captured: dict = {}

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self) -> bytes:
            return json.dumps(
                {
                    "candidates": [
                        {"content": {"parts": [{"text": '{"answerable": true, "answer": "40%"}'}]}}
                    ],
                    "usageMetadata": {"promptTokenCount": 42, "candidatesTokenCount": 11},
                }
            ).encode("utf-8")

    def _fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        return _FakeResp()

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    client = GeminiLLMClient(model_name="gemini-2.5-flash", api_key="test-secret-key-xyz")
    resp = client.generate("sys", "user", timeout_s=15)

    assert "test-secret-key-xyz" not in captured["url"]
    assert captured["headers"].get("x-goog-api-key") == "test-secret-key-xyz"
    assert resp.tokens_in == 42
    assert resp.tokens_out == 11
    assert "40%" in resp.text


def test_lite_plus_generated_answer_verified_and_logged(tmp_path: Path) -> None:
    cfg, engine, store, embedder, doc_id = _setup_rag(tmp_path, profile="lite_plus", llm_backend="gemini")
    try:
        with Session(engine) as session:
            cid = f"{doc_id}:v1:0"
            fake_llm = _FakeLLMClient(
                json.dumps(
                    {
                        "answerable": True,
                        "answer": "Internal assessment is 40% and External is 60%.",
                        "used_chunk_ids": [cid],
                        "needs_human": False,
                        "follow_up": "Want to check grade points too?",
                    }
                )
            )
            resp = answer(
                "Scheme of Examination 40 percent Internal 60 percent External",
                session=session,
                vectorstore=store,
                embedder=embedder,
                llm_client=fake_llm,
                settings=cfg,
            )
            assert resp.mode == "generated"
            assert resp.fallback_used is False
            assert resp.answer == "Internal assessment is 40% and External is 60%."
            assert resp.follow_up == "Want to check grade points too?"
            assert [s.chunk_id for s in resp.sources] == [cid]

            log_row = session.get(ChatLog, resp.log_id)
            assert log_row is not None
            assert log_row.tokens_in == 120
            assert log_row.tokens_out == 35
    finally:
        store.close()
        engine.dispose()


def test_lite_plus_rejects_ungrounded_number_and_falls_back(tmp_path: Path) -> None:
    cfg, engine, store, embedder, doc_id = _setup_rag(tmp_path, profile="lite_plus", llm_backend="gemini")
    try:
        with Session(engine) as session:
            cid = f"{doc_id}:v1:0"
            fake_llm = _FakeLLMClient(
                json.dumps(
                    {
                        "answerable": True,
                        "answer": "Passing marks are 75% overall.",
                        "used_chunk_ids": [cid],
                        "needs_human": False,
                        "follow_up": None,
                    }
                )
            )
            resp = answer(
                "Scheme of Examination 40 percent Internal 60 percent External",
                session=session,
                vectorstore=store,
                embedder=embedder,
                llm_client=fake_llm,
                settings=cfg,
            )
            assert resp.mode == "extractive"
            assert resp.fallback_used is True
            assert resp.answer is None
            assert resp.passages
            assert any("grounding" in w.lower() for w in resp.warnings)
    finally:
        store.close()
        engine.dispose()


def test_lite_plus_rejects_unretrieved_chunk_and_falls_back(tmp_path: Path) -> None:
    cfg, engine, store, embedder, _ = _setup_rag(tmp_path, profile="lite_plus", llm_backend="gemini")
    try:
        with Session(engine) as session:
            fake_llm = _FakeLLMClient(
                json.dumps(
                    {
                        "answerable": True,
                        "answer": "Passing marks are 40%.",
                        "used_chunk_ids": ["fake:v99:0"],
                        "needs_human": False,
                        "follow_up": None,
                    }
                )
            )
            resp = answer(
                "Scheme of Examination 40 percent Internal 60 percent External",
                session=session,
                vectorstore=store,
                embedder=embedder,
                llm_client=fake_llm,
                settings=cfg,
            )
            assert resp.mode == "extractive"
            assert resp.fallback_used is True
            assert resp.answer is None
            assert resp.passages
    finally:
        store.close()
        engine.dispose()


def test_lite_plus_backend_error_falls_back_to_original_text(tmp_path: Path) -> None:
    from app.core.llm import LLMBackendError

    cfg, engine, store, embedder, _ = _setup_rag(tmp_path, profile="lite_plus", llm_backend="gemini")
    try:
        with Session(engine) as session:
            fake_llm = _FakeLLMClient(error=LLMBackendError("Gemini API HTTP 429: quota exceeded"))
            resp = answer(
                "Scheme of Examination 40 percent Internal 60 percent External",
                session=session,
                vectorstore=store,
                embedder=embedder,
                llm_client=fake_llm,
                settings=cfg,
            )
            assert resp.mode == "extractive"
            assert resp.fallback_used is True
            assert resp.answer is None
            assert resp.passages
            assert any("429" in w for w in resp.warnings)
    finally:
        store.close()
        engine.dispose()


def test_lite_plus_explain_simpler_and_target_language_prompts(tmp_path: Path) -> None:
    from app.core.llm import LLMResponse
    from app.core.prompts import SYSTEM_EXPLAIN_SIMPLER

    seen: dict[str, str] = {}

    class _CapturingLLM:
        backend_name = "gemini"
        model_name = "gemini-test"

        def __init__(self, cid: str) -> None:
            self._cid = cid

        def generate(self, system_prompt: str, user_prompt: str, timeout_s: int):
            seen["system"] = system_prompt
            seen["user"] = user_prompt
            return LLMResponse(
                text=json.dumps(
                    {
                        "answerable": True,
                        "answer": "आंतरिक 40% और बाह्य 60% है।",
                        "used_chunk_ids": [self._cid],
                        "needs_human": False,
                        "follow_up": None,
                    }
                ),
                tokens_in=50,
                tokens_out=20,
            )

        def unload(self) -> None:
            return None

    cfg, engine, store, embedder, doc_id = _setup_rag(tmp_path, profile="lite_plus", llm_backend="gemini")
    try:
        with Session(engine) as session:
            resp = answer(
                "Scheme of Examination 40 percent Internal 60 percent External",
                ui_language="hi",
                explain_simpler=True,
                session=session,
                vectorstore=store,
                embedder=embedder,
                llm_client=_CapturingLLM(f"{doc_id}:v1:0"),
                settings=cfg,
            )
            assert resp.mode == "generated"
            assert seen["system"] == SYSTEM_EXPLAIN_SIMPLER
            assert "Hindi" in seen["user"]
            assert "40%" in (resp.answer or "")
    finally:
        store.close()
        engine.dispose()


def test_greetings_reply_friendly_and_sensitive_still_escalates(tmp_path: Path) -> None:
    cfg, engine, store, embedder, _ = _setup_rag(tmp_path)
    try:
        with Session(engine) as session:
            hi = answer("hello", ui_language="en", session=session, vectorstore=store, embedder=embedder, settings=cfg)
            assert hi.mode == "greeting"
            assert hi.answerable is True
            assert "hello" in (hi.answer or "").lower()
            assert hi.sources == []

            namaste = answer("नमस्ते", ui_language="hi", session=session, vectorstore=store, embedder=embedder, settings=cfg)
            assert namaste.mode == "greeting"
            assert "नमस्ते" in (namaste.answer or "")

            thanks = answer("thank you!", ui_language="en", session=session, vectorstore=store, embedder=embedder, settings=cfg)
            assert thanks.mode == "greeting"
            assert "welcome" in (thanks.answer or "").lower()

            # A greeting combined with a sensitive keyword MUST still escalate!
            esc = answer("hello seniors are doing ragging in hostel", ui_language="en", session=session, vectorstore=store, embedder=embedder, settings=cfg)
            assert esc.escalation_reason == "sensitive"
            assert esc.mode == "escalation"
    finally:
        store.close()
        engine.dispose()
