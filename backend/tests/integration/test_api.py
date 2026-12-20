"""Integration tests for Milestone 7 FastAPI routes, RBAC, Argon2/JWT auth, and security headers."""

from __future__ import annotations

from pathlib import Path

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.auth import create_user
from app.api.server import create_app
from app.config import Settings
from app.core.ingest import ingest_pdf
from app.core.vectorstore import init_vector_store
from app.db.session import create_db_engine, init_db
from tests.unit.test_ingest import _FakeEmbedder, _build_pdf_bytes


def _make_client(tmp_path: Path, **cfg_overrides):
    defaults = {
        "_env_file": None,
        "database_url": f"sqlite:///{(tmp_path / 'api.db').as_posix()}",
        "chroma_path": str(tmp_path / "chroma"),
        "embed_model": "fake-test-model",
        "embed_dim": 64,
        "max_distance": 0.65,
        "jwt_secret": "test-only-jwt-secret-key-at-least-32-chars",
        "api_rate_limit_per_min": 200,
        "access_code_max_attempts": 5,
    }
    defaults.update(cfg_overrides)
    cfg = Settings(**defaults)
    engine = create_db_engine(cfg.database_url)
    init_db(engine)
    store = init_vector_store(settings=cfg)
    embedder = _FakeEmbedder(dim=64)

    with Session(engine) as session:
        create_user(email="admin@college.edu", password="AdminStrongPassword!1", role="admin", session=session)
        create_user(email="staff@college.edu", password="StaffStrongPassword!1", role="staff", session=session)
        create_user(email="student@college.edu", password="StudentStrongPassword!1", role="student", session=session)
        pdf = _build_pdf_bytes(["Scheme of Examination 40 percent Internal 60 percent External passing 40 percent."])
        ingest_pdf(
            pdf_bytes=pdf,
            filename="exam_rules.pdf",
            session=session,
            vectorstore=store,
            embedder=embedder,
            settings=cfg,
            uploads_dir=tmp_path / "uploads",
        )

    app = create_app(settings=cfg, vectorstore=store, embedder=embedder)
    client = TestClient(app)
    return client, store, engine


def _login(client: TestClient, email: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def _substitute_path_params(path: str) -> str:
    return (
        path.replace("{ticket_id}", "fake-id")
        .replace("{doc_id}", "fake-id")
        .replace("{scholarship_id}", "fake-id")
        .replace("{faq_id}", "fake-id")
        .replace("{job_id}", "fake-id")
        .replace("{version}", "1")
    )


def test_every_admin_route_rejects_unauthenticated_and_student_requests(tmp_path: Path) -> None:
    client, store, engine = _make_client(tmp_path)
    try:
        openapi_paths = client.app.openapi()["paths"]
        admin_routes = [
            (method.upper(), path)
            for path, ops in openapi_paths.items()
            if path.startswith("/api/admin")
            for method in ops.keys()
            if method.lower() in {"get", "post", "put", "patch", "delete"}
        ]
        assert len(admin_routes) >= 10

        # 1) Unauthenticated -> EVERY /api/admin route must return 401 or 403 with uniform error shape.
        for method, path in admin_routes:
            url = _substitute_path_params(path)
            resp = client.request(method, url)
            assert resp.status_code in (401, 403), f"{method} {path} returned {resp.status_code}"
            body = resp.json()
            assert "error" in body and "code" in body["error"] and "message" in body["error"]
            assert resp.headers.get("x-content-type-options") == "nosniff"
            assert resp.headers.get("x-frame-options") == "DENY"
            assert resp.headers.get("cache-control") == "no-store"

        # 2) Student JWT -> EVERY /api/admin route must return 403.
        stu_tokens = _login(client, "student@college.edu", "StudentStrongPassword!1")
        stu_headers = {"Authorization": f"Bearer {stu_tokens['access_token']}"}
        for method, path in admin_routes:
            url = _substitute_path_params(path)
            resp = client.request(method, url, headers=stu_headers)
            assert resp.status_code == 403, f"Student on {method} {path} returned {resp.status_code}"
    finally:
        store.close()
        engine.dispose()


def test_argon2_login_refresh_and_staff_admin_rbac(tmp_path: Path) -> None:
    client, store, engine = _make_client(tmp_path)
    try:
        bad = client.post("/api/auth/login", json={"email": "admin@college.edu", "password": "wrong"})
        assert bad.status_code == 401
        assert bad.json()["error"]["code"] == "unauthorized"

        tokens = _login(client, "admin@college.edu", "AdminStrongPassword!1")
        refreshed = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
        assert refreshed.status_code == 200
        access = refreshed.json()["access_token"]

        dash = client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {access}"})
        assert dash.status_code == 200
        assert "answer_quality" in dash.json()

        # Staff can read dashboard but CANNOT delete documents (admin-only).
        staff_tokens = _login(client, "staff@college.edu", "StaffStrongPassword!1")
        staff_headers = {"Authorization": f"Bearer {staff_tokens['access_token']}"}
        assert client.get("/api/admin/dashboard", headers=staff_headers).status_code == 200
        assert client.delete("/api/admin/documents/any-id", headers=staff_headers).status_code == 403
    finally:
        store.close()
        engine.dispose()


def test_end_to_end_chat_ticket_track_and_student_isolation(tmp_path: Path) -> None:
    client, store, engine = _make_client(tmp_path)
    try:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["distance_space"] == "cosine"

        # Chat
        chat_res = client.post(
            "/api/chat",
            json={"question": "examination passing 40 percent internal external", "ui_language": "en"},
        )
        assert chat_res.status_code == 200
        assert chat_res.json()["answerable"] is True
        assert chat_res.json()["passages"][0]["page"] == 1

        # Create two opt-in My Space profiles
        prof_a = client.post("/api/student/profile", json={"language": "en"}).json()
        prof_b = client.post("/api/student/profile", json={"language": "hi"}).json()
        hdr_a = {"Authorization": f"Bearer {prof_a['access_token']}"}
        hdr_b = {"Authorization": f"Bearer {prof_b['access_token']}"}

        t_res = client.post(
            "/api/tickets",
            json={"question": "Need exam form clarification", "reason": "user_request"},
            headers=hdr_a,
        )
        assert t_res.status_code == 201
        ticket = t_res.json()

        # Track anonymously by public code
        tracked = client.get(f"/api/tickets/track/{ticket['public_code']}")
        assert tracked.status_code == 200
        assert tracked.json()["ticket_id"] == ticket["ticket_id"]

        # Student B CANNOT read or reply to Student A's ticket.
        assert client.get(f"/api/student/tickets/{ticket['ticket_id']}", headers=hdr_b).status_code == 404
        assert (
            client.post(
                f"/api/student/tickets/{ticket['ticket_id']}/reply",
                json={"body": "hijack attempt"},
                headers=hdr_b,
            ).status_code
            == 403
        )

        # Staff resolves ticket with reply; Student A reopens with follow-up.
        staff_tok = _login(client, "staff@college.edu", "StaffStrongPassword!1")["access_token"]
        staff_hdr = {"Authorization": f"Bearer {staff_tok}"}
        resolved = client.patch(
            f"/api/admin/tickets/{ticket['ticket_id']}",
            json={"new_status": "resolved", "reply_body": "Check the exam notice board."},
            headers=staff_hdr,
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "resolved"

        reopened = client.post(
            f"/api/student/tickets/{ticket['ticket_id']}/reply",
            json={"body": "Thanks, what about late fees?"},
            headers=hdr_a,
        )
        assert reopened.status_code == 200
        assert reopened.json()["status"] == "open"

        # New student endpoints: resources + checklist-templates require student JWT.
        assert client.get("/api/student/resources").status_code == 401
        assert client.get("/api/student/checklist-templates").status_code == 401
        res_r = client.get("/api/student/resources", headers=hdr_a)
        assert res_r.status_code == 200
        assert "resources" in res_r.json() and "support" in res_r.json()

        admin_tok = _login(client, "admin@college.edu", "AdminStrongPassword!1")["access_token"]
        admin_hdr = {"Authorization": f"Bearer {admin_tok}"}
        tpl_create = client.post(
            "/api/admin/checklist-templates",
            json={
                "topic": "exam",
                "title": "Exam Form Checklist",
                "items": [{"task": "Verify hall ticket", "required_doc": "ID card"}],
            },
            headers=admin_hdr,
        )
        assert tpl_create.status_code == 201
        tpl_list = client.get("/api/student/checklist-templates", headers=hdr_a)
        assert tpl_list.status_code == 200
        assert any(t["title"] == "Exam Form Checklist" for t in tpl_list.json())

        # Public available-docs endpoint returns friendly metadata only (no raw filenames or drafts).
        pub_docs = client.get("/api/documents")
        assert pub_docs.status_code == 200
        assert isinstance(pub_docs.json(), list)
        assert all(".pdf" not in str(d.get("title", "")).lower() for d in pub_docs.json())
        assert all("doc_id" not in d for d in pub_docs.json())
    finally:
        store.close()
        engine.dispose()


def test_api_rate_limit_returns_429_uniform_error(tmp_path: Path) -> None:
    client, store, engine = _make_client(tmp_path, api_rate_limit_per_min=3)
    try:
        for _ in range(3):
            r = client.get("/api/tickets/track/TKT-NONE-0000")
            assert r.status_code == 404
        limited = client.get("/api/tickets/track/TKT-NONE-0000")
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "rate_limited"
    finally:
        store.close()
        engine.dispose()
