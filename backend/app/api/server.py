"""FastAPI server factory (run with EXACTLY ONE worker for ChromaDB safety).

Usage (from ``backend/`` with venv activated):
    uvicorn app.api.server:app --host 127.0.0.1 --port 8000 --workers 1
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import sessionmaker

from app.api.auth import ApiRateLimiter, resolve_jwt_secret
from app.api.routes_admin import router as admin_router
from app.api.routes_public import router as public_router
from app.api.routes_student import router as student_router
from app.config import Settings, get_settings
from app.core.doc_workflow import (
    CanaryBlockedError,
    IngestBusyError,
    IntegrityMismatchError,
    WorkflowError,
    recover_stale_jobs,
)
from app.core.embeddings import Embedder, create_embedder
from app.core.ingest import IngestError
from app.core.safety import InputValidationError
from app.core.tickets import (
    AccessCodeRateLimiter,
    InvalidTransitionError,
    RateLimitError,
    TicketAccessError,
)
from app.core.vectorstore import VectorStore, init_vector_store
from app.db.session import create_db_engine, init_db


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def create_app(
    *,
    settings: Settings | None = None,
    vectorstore: VectorStore | None = None,
    embedder: Embedder | None = None,
) -> FastAPI:
    """Create the configured FastAPI application wrapping ``app/core``."""
    cfg = settings or get_settings()
    engine = create_db_engine(cfg.database_url)
    init_db(engine)
    store = vectorstore if vectorstore is not None else init_vector_store(settings=cfg)
    emb = embedder if embedder is not None else create_embedder(cfg)

    app = FastAPI(title="AI Student Assistance Platform API", version="0.1.0")
    app.state.settings = cfg
    app.state.engine = engine
    app.state.session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    with app.state.session_factory() as _startup_session:
        recovered = recover_stale_jobs(_startup_session)
    app.state.recovered_stale_jobs = recovered
    ok_state, missing_state = store.check_state_field_coverage()
    app.state.chroma_missing_state_count = missing_state if not ok_state else 0
    app.state.vectorstore = store
    app.state.embedder = emb
    app.state.jwt_secret = resolve_jwt_secret(cfg)
    app.state.rate_limiter = ApiRateLimiter()
    app.state.access_code_limiter = AccessCodeRateLimiter()

    # Explicit CORS allow-list (never wildcard with credentials).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def security_and_rate_limit(request: Request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        if request.url.path != "/api/health":
            if not app.state.rate_limiter.check(client_ip, cfg.api_rate_limit_per_min):
                return _error_response(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "rate_limited",
                    "Too many requests. Please slow down.",
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-XSS-Protection"] = "0"
        if request.url.path.startswith(("/api/admin", "/api/auth", "/api/student")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(HTTPException)
    async def http_exc_handler(_req: Request, exc: HTTPException):
        code_map = {
            401: "unauthorized",
            403: "forbidden",
            404: "not_found",
            429: "rate_limited",
        }
        return _error_response(
            exc.status_code,
            code_map.get(exc.status_code, f"http_{exc.status_code}"),
            str(exc.detail),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(_req: Request, exc: RequestValidationError):
        return _error_response(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "validation_error",
            str(exc.errors()),
        )

    @app.exception_handler(InputValidationError)
    async def input_exc_handler(_req: Request, exc: InputValidationError):
        return _error_response(status.HTTP_400_BAD_REQUEST, "invalid_input", str(exc))

    @app.exception_handler(IngestError)
    async def ingest_exc_handler(_req: Request, exc: IngestError):
        return _error_response(status.HTTP_400_BAD_REQUEST, "ingest_error", str(exc))

    @app.exception_handler(IngestBusyError)
    async def busy_exc_handler(_req: Request, exc: IngestBusyError):
        return _error_response(status.HTTP_409_CONFLICT, "ingest_busy", str(exc))

    @app.exception_handler(CanaryBlockedError)
    async def canary_exc_handler(_req: Request, exc: CanaryBlockedError):
        return _error_response(status.HTTP_409_CONFLICT, "canary_blocked", str(exc))

    @app.exception_handler(IntegrityMismatchError)
    async def integrity_exc_handler(_req: Request, exc: IntegrityMismatchError):
        return _error_response(status.HTTP_409_CONFLICT, "integrity_mismatch", str(exc))

    @app.exception_handler(WorkflowError)
    async def workflow_exc_handler(_req: Request, exc: WorkflowError):
        return _error_response(status.HTTP_400_BAD_REQUEST, "workflow_error", str(exc))

    @app.exception_handler(InvalidTransitionError)
    async def transition_exc_handler(_req: Request, exc: InvalidTransitionError):
        return _error_response(status.HTTP_409_CONFLICT, "invalid_transition", str(exc))

    @app.exception_handler(TicketAccessError)
    async def access_exc_handler(_req: Request, exc: TicketAccessError):
        return _error_response(status.HTTP_403_FORBIDDEN, "forbidden", str(exc))

    @app.exception_handler(RateLimitError)
    async def ratelimit_exc_handler(_req: Request, exc: RateLimitError):
        return _error_response(status.HTTP_429_TOO_MANY_REQUESTS, "rate_limited", str(exc))

    @app.exception_handler(Exception)
    async def fallback_exc_handler(_req: Request, _exc: Exception):
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "internal_error",
            "An unexpected server error occurred.",
        )

    app.include_router(public_router)
    app.include_router(student_router)
    app.include_router(admin_router)
    return app


def get_app() -> FastAPI:
    """Lazy ASGI entry point so importing this module does not touch Chroma prematurely."""
    return create_app()
