"""Tests for the daily-update draft/publish/reuse/canary/rollback document workflow."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.core.checklist import create_checklist_template
from app.core.dashboard import create_faq_entry
from app.core.doc_workflow import (
    _INGEST_LOCK,
    CanaryBlockedError,
    IngestBusyError,
    IntegrityMismatchError,
    delete_version,
    list_versions,
    preview_draft,
    publish_draft,
    restore_version,
    submit_draft_upload,
)
from app.core.rag import answer
from app.core.recommend import create_scholarship
from app.core.vectorstore import init_vector_store
from app.db.models import AuditLog, ChecklistTemplate, DocumentVersion, FaqEntry, Scholarship
from app.db.session import create_db_engine, init_db
from tests.unit.test_ingest import _FakeEmbedder, _build_pdf_bytes


def _setup(tmp_path: Path, **cfg_overrides):
    defaults = {
        "_env_file": None,
        "database_url": f"sqlite:///{(tmp_path / 'wf.db').as_posix()}",
        "chroma_path": str(tmp_path / "chroma"),
        "embed_model": "fake-wf-model",
        "embed_dim": 64,
        "max_distance": 0.9,
        "canary_max_fail": 0,
        "change_warn_percent": 30.0,
        "version_retention": 2,
    }
    defaults.update(cfg_overrides)
    cfg = Settings(**defaults)
    engine = create_db_engine(cfg.database_url)
    init_db(engine)
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    store = init_vector_store(settings=cfg)
    embedder = _FakeEmbedder(dim=64)
    uploads = tmp_path / "uploads"

    canary_path = tmp_path / "canary.jsonl"
    canary_path.write_text(
        json.dumps(
            {
                "id": "c1",
                "language": "en",
                "query": "Scheme of Examination passing 40 percent",
                "expected_page": 1,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return cfg, engine, sf, store, embedder, uploads, canary_path


def test_draft_invisible_to_students_and_preview_works(tmp_path: Path) -> None:
    cfg, engine, sf, store, embedder, uploads, canary = _setup(tmp_path)
    try:
        pdf_v1 = _build_pdf_bytes(
            [
                "Scheme of Examination: passing 40 percent internal external alpha policy.",
                "Page two library hours open 9am to 6pm unchanged rule.",
            ],
            title="Policy",
        )
        sub1 = submit_draft_upload(
            pdf_bytes=pdf_v1,
            filename="policy.pdf",
            session_factory=sf,
            vectorstore=store,
            embedder=embedder,
            settings=cfg,
            uploads_dir=uploads,
            canary_path=canary,
            run_async=False,
        )
        assert sub1.status == "ready"
        doc_id = sub1.doc_id

        # Student MUST NOT see draft text.
        with sf() as session:
            stu_resp = answer(
                "alpha policy passing 40 percent",
                session=session,
                vectorstore=store,
                embedder=embedder,
                settings=cfg,
            )
            assert stu_resp.answerable is False
            assert stu_resp.sources == []

        # Admin preview MUST see draft text.
        prev_hits = preview_draft(doc_id, 1, "alpha policy", vectorstore=store, embedder=embedder)
        assert prev_hits and prev_hits[0]["state"] == "draft"

        # Publish v1 -> now student sees it WITH published_at date!
        with sf() as session:
            pub = publish_draft(doc_id, 1, actor="admin@test", session=session, vectorstore=store, settings=cfg)
            assert pub["status"] == "published"
            stu_after = answer(
                "alpha policy passing 40 percent",
                session=session,
                vectorstore=store,
                embedder=embedder,
                settings=cfg,
            )
            assert stu_after.answerable is True
            assert stu_after.sources[0].filename == "policy.pdf"
            assert stu_after.sources[0].page == 1
            assert stu_after.sources[0].published_at is not None
    finally:
        store.close()
        engine.dispose()


def test_incremental_reuse_change_summary_and_failed_publish_rollback(tmp_path: Path) -> None:
    cfg, engine, sf, store, embedder, uploads, canary = _setup(tmp_path)
    try:
        p1 = "Scheme of Examination: passing 40 percent internal external alpha policy."
        p2 = "Page two library rules unchanged content for reuse test."
        p3 = "Page three hostel rules unchanged content for reuse test."

        pdf_v1 = _build_pdf_bytes([p1, p2, p3], title="Policy")
        sub1 = submit_draft_upload(
            pdf_bytes=pdf_v1, filename="policy.pdf", session_factory=sf, vectorstore=store,
            embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary, run_async=False,
        )
        doc_id = sub1.doc_id
        with sf() as session:
            sch = create_scholarship(name="Merit Grant", source_doc_id=doc_id, source_page=1, verified_by="admin", session=session)
            faq = create_faq_entry(language="en", question="Pass?", answer_simple="40%", source_doc_id=doc_id, source_page=1, verified_by="admin", session=session, vectorstore=store, embedder=embedder)
            tpl = create_checklist_template(topic="exam", title="Exam Checklist", items=[{"task": "Read rules", "source_doc_id": doc_id, "source_page": 1}], session=session)
            publish_draft(doc_id, 1, actor="admin", session=session, vectorstore=store, settings=cfg)

        # Identical upload -> unchanged no-op.
        sub_dup = submit_draft_upload(
            pdf_bytes=pdf_v1, filename="policy.pdf", doc_id=doc_id, session_factory=sf,
            vectorstore=store, embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary, run_async=False,
        )
        assert sub_dup.status == "unchanged"

        # 1-page edit -> pages 2 and 3 MUST be reused without re-embedding!
        pdf_v2 = _build_pdf_bytes(
            ["Scheme of Examination: passing 40 percent UPDATED BETA POLICY.", p2, p3],
            title="Policy",
        )
        sub2 = submit_draft_upload(
            pdf_bytes=pdf_v2, filename="policy.pdf", doc_id=doc_id, session_factory=sf,
            vectorstore=store, embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary, run_async=False,
        )
        assert sub2.status == "ready"
        with sf() as session:
            vers = list_versions(doc_id, session=session)
            v2 = next(v for v in vers if v["version"] == 2)
            assert v2["reused_chunks"] == 2
            assert v2["embedded_chunks"] == 1
            assert v2["change_summary"]["pages_changed"] == [1]

        # Inject failure during publish -> OLD v1 MUST stay live and searchable!
        def _boom(stage: str) -> None:
            if stage == "before_sql_commit":
                raise RuntimeError("Simulated DB crash")

        with sf() as session:
            with pytest.raises(RuntimeError, match="Simulated DB crash"):
                publish_draft(
                    doc_id, 2, actor="admin", session=session, vectorstore=store,
                    settings=cfg, fail_injector=_boom,
                )
            # v1 still active, v2 still draft!
            resp = answer(
                "alpha policy passing 40 percent",
                session=session, vectorstore=store, embedder=embedder, settings=cfg,
            )
            assert resp.answerable is True
            assert "alpha policy" in resp.passages[0].snippet.lower()
            assert "BETA" not in resp.passages[0].snippet

        # Real publish succeeds & flags dependent Scholarship, FAQ, ChecklistTemplate.
        with sf() as session:
            pub2 = publish_draft(doc_id, 2, actor="admin", session=session, vectorstore=store, settings=cfg)
            assert pub2["previous_version"] == 1
            assert session.get(Scholarship, sch.scholarship_id).needs_reverification is True
            assert session.get(FaqEntry, faq.faq_id).needs_reverification is True
            assert session.get(ChecklistTemplate, tpl.template_id).needs_reverification is True

        # Uploading archived v1 offers Restore instead of creating new version.
        sub_arch = submit_draft_upload(
            pdf_bytes=pdf_v1, filename="policy.pdf", doc_id=doc_id, session_factory=sf,
            vectorstore=store, embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary, run_async=False,
        )
        assert sub_arch.status == "matches_archived"
        assert sub_arch.archived_version == 1

        # Rollback restores v1 cleanly and writes rollback audit log.
        rb = restore_version(
            doc_id, 1, actor="admin", session_factory=sf, vectorstore=store,
            embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary,
        )
        assert rb["restored_from_version"] == 1
        with sf() as session:
            audits = [a.action for a in session.execute(select(AuditLog)).scalars().all()]
            assert "rollback" in audits
    finally:
        store.close()
        engine.dispose()


def test_canary_blocks_broken_pdf_and_retention_and_tampered_rollback(tmp_path: Path) -> None:
    cfg, engine, sf, store, embedder, uploads, canary = _setup(tmp_path, version_retention=1)
    try:
        # Broken PDF with 0 extractable text -> blocked by canary gate!
        empty_pdf = _build_pdf_bytes([""], title="Empty")
        sub_empty = submit_draft_upload(
            pdf_bytes=empty_pdf, filename="empty.pdf", session_factory=sf, vectorstore=store,
            embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary, run_async=False,
        )
        with sf() as session:
            with pytest.raises(CanaryBlockedError):
                publish_draft(sub_empty.doc_id, 1, actor="admin", session=session, vectorstore=store, settings=cfg)

        # Publish 3 versions with retention=1 -> oldest archived version is purged.
        p_ok = "Scheme of Examination: passing 40 percent version "
        doc_id = None
        for tag in ("one", "two", "three"):
            pdf = _build_pdf_bytes([p_ok + tag], title="Ret")
            sub = submit_draft_upload(
                pdf_bytes=pdf, filename="ret.pdf", doc_id=doc_id, session_factory=sf,
                vectorstore=store, embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary, run_async=False,
            )
            doc_id = sub.doc_id
            with sf() as session:
                publish_draft(doc_id, sub.version, actor="admin", session=session, vectorstore=store, settings=cfg)

        with sf() as session:
            archived_vers = [v["version"] for v in list_versions(doc_id, session=session) if v["status"] == "archived"]
            assert archived_vers == [2]  # v1 purged by retention=1!

            # Tamper stored PDF of archived v2 -> rollback MUST fail SHA-256 check.
            v2_row = session.get(DocumentVersion, f"{doc_id}:v2")
            Path(v2_row.stored_path).write_bytes(b"%PDF-1.4 tampered bytes!")

        with pytest.raises(IntegrityMismatchError):
            restore_version(
                doc_id, 2, actor="admin", session_factory=sf, vectorstore=store,
                embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary,
            )

        with sf() as session:
            assert delete_version(doc_id, 2, actor="admin", session=session, vectorstore=store) is True
    finally:
        store.close()
        engine.dispose()


def test_canary_override_is_audit_logged(tmp_path: Path) -> None:
    cfg, engine, sf, store, embedder, uploads, canary = _setup(tmp_path, canary_max_fail=0)
    try:
        # Unrelated content fails canary (expected page 1 of exam policy).
        bad_pdf = _build_pdf_bytes(["Completely unrelated astronomy stars galaxies."], title="Bad")
        sub = submit_draft_upload(
            pdf_bytes=bad_pdf, filename="bad.pdf", session_factory=sf, vectorstore=store,
            embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary, run_async=False,
        )
        # Keep page 1 mismatch by forcing a canary failure record
        with sf() as session:
            v = session.get(DocumentVersion, f"{sub.doc_id}:v1")
            v.canary_results_json = json.dumps({"total": 1, "passed": 0, "failed": 1, "blocked": True, "block_reason": "Failed"})
            session.commit()

            with pytest.raises(CanaryBlockedError):
                publish_draft(sub.doc_id, 1, actor="admin", session=session, vectorstore=store, settings=cfg)
            with pytest.raises(CanaryBlockedError):
                publish_draft(sub.doc_id, 1, actor="admin", override_canary=True, override_reason="  ", session=session, vectorstore=store, settings=cfg)

            publish_draft(
                sub.doc_id, 1, actor="dean@college.edu", override_canary=True,
                override_reason="Approved temporary notice.", session=session, vectorstore=store, settings=cfg,
            )
            actions = [a.action for a in session.execute(select(AuditLog)).scalars().all()]
            assert "canary_override" in actions
    finally:
        store.close()
        engine.dispose()


def test_concurrent_uploads_are_serialized_or_rejected(tmp_path: Path) -> None:
    cfg, engine, sf, store, embedder, uploads, canary = _setup(tmp_path)
    try:
        pdf = _build_pdf_bytes(["Scheme of Examination passing 40 percent."], title="Lock")
        # Hold lock manually -> second upload with wait_for_lock=False raises IngestBusyError!
        _INGEST_LOCK.acquire()
        try:
            with pytest.raises(IngestBusyError):
                submit_draft_upload(
                    pdf_bytes=pdf, filename="lock.pdf", session_factory=sf, vectorstore=store,
                    embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary,
                    run_async=False, wait_for_lock=False,
                )
        finally:
            _INGEST_LOCK.release()

        # Verify wait_for_lock=True succeeds right after lock releases.
        sub = submit_draft_upload(
            pdf_bytes=pdf, filename="lock.pdf", session_factory=sf, vectorstore=store,
            embedder=embedder, settings=cfg, uploads_dir=uploads, canary_path=canary,
            run_async=False, wait_for_lock=True,
        )
        assert sub.status == "ready"
    finally:
        store.close()
        engine.dispose()


def test_startup_marks_stale_queued_and_processing_jobs_failed(tmp_path: Path) -> None:
    from app.core.doc_workflow import recover_stale_jobs
    from app.db.models import IngestJob

    cfg, engine, sf, store, _, _, _ = _setup(tmp_path)
    try:
        with sf() as session:
            session.add_all(
                [
                    IngestJob(job_id="j_q", doc_id="d1", version=1, status="queued", progress_pct=0.0, message="Queued"),
                    IngestJob(job_id="j_p", doc_id="d2", version=1, status="processing", progress_pct=45.0, message="Working"),
                    IngestJob(job_id="j_r", doc_id="d3", version=1, status="ready", progress_pct=100.0, message="Done"),
                ]
            )
            session.commit()

            count = recover_stale_jobs(session)
            assert count == 2
            assert session.get(IngestJob, "j_q").status == "failed"
            assert session.get(IngestJob, "j_p").status == "failed"
            assert "interrupted" in session.get(IngestJob, "j_p").message.lower()
            assert session.get(IngestJob, "j_r").status == "ready"
    finally:
        store.close()
        engine.dispose()


def test_chroma_missing_state_field_is_detected(tmp_path: Path) -> None:
    cfg, engine, _sf, store, _, _, _ = _setup(tmp_path)
    try:
        store.upsert_records(
            ids=["legacy:v1:0"],
            documents=["Old record without state metadata"],
            embeddings=[[1.0] + [0.0] * 63],
            metadatas=[{"doc_id": "legacy", "version": 1, "page": 1}],
        )
        ok, missing = store.check_state_field_coverage()
        assert ok is False
        assert missing == 1
    finally:
        store.close()
        engine.dispose()


def test_lock_released_when_db_insert_fails_before_job_start(tmp_path: Path) -> None:
    """Reproduces the exact bug where a CHECK constraint failure leaked _INGEST_LOCK forever."""
    from app.core.doc_workflow import is_ingest_lock_held, list_recent_jobs

    cfg, engine, sf, store, embedder, uploads, canary = _setup(tmp_path)
    try:
        pdf = _build_pdf_bytes(["Scheme of Examination passing 40 percent."], title="LeakTest")

        # First call fails on DB insert after _INGEST_LOCK is acquired.
        calls = {"n": 0}

        class _FailingSessionCtx:
            def __init__(self, real_session) -> None:
                self._s = real_session

            def __enter__(self):
                return self._s

            def __exit__(self, exc_type, exc, tb):
                self._s.close()
                return False

        def _failing_sf():
            calls["n"] += 1
            if calls["n"] == 2:
                # 2nd session open is right after _INGEST_LOCK.acquire()
                raise RuntimeError("Simulated CHECK constraint failed: ck_documents_status")
            return _FailingSessionCtx(sf())

        with pytest.raises(RuntimeError, match="ck_documents_status"):
            submit_draft_upload(
                pdf_bytes=pdf,
                filename="leak.pdf",
                session_factory=_failing_sf,  # type: ignore[arg-type]
                vectorstore=store,
                embedder=embedder,
                settings=cfg,
                uploads_dir=uploads,
                canary_path=canary,
                run_async=False,
                wait_for_lock=False,
            )

        # Lock MUST be released so the next upload is NOT permanently blocked.
        assert is_ingest_lock_held() is False

        sub = submit_draft_upload(
            pdf_bytes=pdf,
            filename="leak.pdf",
            session_factory=sf,
            vectorstore=store,
            embedder=embedder,
            settings=cfg,
            uploads_dir=uploads,
            canary_path=canary,
            run_async=False,
            wait_for_lock=False,
        )
        assert sub.status == "ready"
        with sf() as session:
            jobs = list_recent_jobs(session)
            assert jobs and jobs[0]["job_id"] == sub.job_id
    finally:
        store.close()
        engine.dispose()


class _CanaryFakeEmbedder:
    def embed_query(self, text: str) -> list[float]:
        return [0.0]


class _CanaryFakeVectorStore:
    def __init__(self, hits: list[dict]) -> None:
        self._hits = hits

    def query(self, query_embedding: list[float], n_results: int = 5, where: dict | None = None) -> list[dict]:
        return self._hits[:n_results]


def _write_single_canary(tmp_path: Path, item: dict) -> Path:
    path = tmp_path / "canary.jsonl"
    path.write_text(json.dumps(item) + "\n", encoding="utf-8")
    return path


def test_canary_passes_on_expected_page(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from app.core.doc_workflow import run_canary_against_draft

    canary_path = _write_single_canary(
        tmp_path,
        {
            "id": "q_page",
            "language": "en",
            "query": "passing scheme",
            "expected_page": 2,
            "expected_key_facts": ["40% Internal / 60% External", "40%"],
        },
    )
    store = _CanaryFakeVectorStore(
        [{"chunk_id": "c1", "document": "unrelated text", "metadata": {"page": 2}, "distance": 0.25}]
    )
    res = run_canary_against_draft(
        doc_id="d1",
        version=1,
        chunk_count=1,
        vectorstore=store,  # type: ignore[arg-type]
        embedder=_CanaryFakeEmbedder(),  # type: ignore[arg-type]
        settings=SimpleNamespace(canary_max_fail=2),  # type: ignore[arg-type]
        canary_path=canary_path,
    )
    assert res["passed"] == 1
    assert res["failed"] == 0
    assert res["items"][0]["passed"] is True
    assert res["items"][0]["matched_by"] == "page"


def test_canary_passes_when_page_differs_but_single_chunk_has_all_facts(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from app.core.doc_workflow import run_canary_against_draft

    canary_path = _write_single_canary(
        tmp_path,
        {
            "id": "q_facts",
            "language": "en",
            "query": "passing split",
            "expected_page": 2,
            "expected_key_facts": ["40% Internal / 60% External", "40%"],
        },
    )
    store = _CanaryFakeVectorStore(
        [
            {
                "chunk_id": "c1",
                "document": "Evaluation: 40%   INTERNAL / 60%\nexternal. Minimum passing marks 40%.",
                "metadata": {"page": 42},
                "distance": 0.30,
            }
        ]
    )
    res = run_canary_against_draft(
        doc_id="d1",
        version=1,
        chunk_count=1,
        vectorstore=store,  # type: ignore[arg-type]
        embedder=_CanaryFakeEmbedder(),  # type: ignore[arg-type]
        settings=SimpleNamespace(canary_max_fail=2),  # type: ignore[arg-type]
        canary_path=canary_path,
    )
    assert res["passed"] == 1
    assert res["failed"] == 0
    assert res["items"][0]["passed"] is True
    assert res["items"][0]["matched_by"] == "facts"


def test_canary_fails_when_page_and_facts_are_both_missing(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from app.core.doc_workflow import run_canary_against_draft

    canary_path = _write_single_canary(
        tmp_path,
        {
            "id": "q_miss",
            "language": "en",
            "query": "passing split",
            "expected_page": 2,
            "expected_key_facts": ["40% Internal / 60% External", "40%"],
        },
    )
    store = _CanaryFakeVectorStore(
        [{"chunk_id": "c1", "document": "Library hours are 9am to 6pm.", "metadata": {"page": 15}, "distance": 0.45}]
    )
    res = run_canary_against_draft(
        doc_id="d1",
        version=1,
        chunk_count=1,
        vectorstore=store,  # type: ignore[arg-type]
        embedder=_CanaryFakeEmbedder(),  # type: ignore[arg-type]
        settings=SimpleNamespace(canary_max_fail=2),  # type: ignore[arg-type]
        canary_path=canary_path,
    )
    assert res["passed"] == 0
    assert res["failed"] == 1
    assert res["items"][0]["passed"] is False
    assert res["items"][0]["matched_by"] is None


def test_canary_fails_when_facts_are_split_across_two_chunks(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from app.core.doc_workflow import run_canary_against_draft

    canary_path = _write_single_canary(
        tmp_path,
        {
            "id": "q_split",
            "language": "en",
            "query": "passing split",
            "expected_page": 2,
            "expected_key_facts": ["40% Internal / 60% External", "75% attendance"],
        },
    )
    store = _CanaryFakeVectorStore(
        [
            {"chunk_id": "c1", "document": "Scheme is 40% Internal / 60% External.", "metadata": {"page": 22}, "distance": 0.28},
            {"chunk_id": "c2", "document": "Students need 75% attendance.", "metadata": {"page": 23}, "distance": 0.31},
        ]
    )
    res = run_canary_against_draft(
        doc_id="d1",
        version=1,
        chunk_count=2,
        vectorstore=store,  # type: ignore[arg-type]
        embedder=_CanaryFakeEmbedder(),  # type: ignore[arg-type]
        settings=SimpleNamespace(canary_max_fail=2),  # type: ignore[arg-type]
        canary_path=canary_path,
    )
    assert res["passed"] == 0
    assert res["failed"] == 1
    assert res["items"][0]["passed"] is False
    assert res["items"][0]["matched_by"] is None
