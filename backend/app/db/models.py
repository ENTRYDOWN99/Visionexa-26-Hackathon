"""SQLAlchemy 2.x ORM models for SQLite persistence.

Conventions:
- All timestamps are stored as ISO-8601 UTC strings (``YYYY-MM-DDTHH:MM:SS.ffffff+00:00``).
- JSON arrays (e.g., ``degree_levels``, ``categories``, ``states``, ``interests``,
  ``sources_json``, ``chunk_ids_json``) are stored as TEXT. An empty JSON array ``"[]"``
  means "any" for scholarship eligibility filters.
- Enum-like fields are enforced with SQLite CHECK constraints.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

VALID_CATEGORIES = ("general", "scholarship", "procedure", "support", "resource", "faq")
VALID_DOC_STATUSES = ("active", "archived", "draft", "failed")
VALID_JOB_STATUSES = ("queued", "processing", "ready", "failed")
VALID_TICKET_REASONS = ("low_confidence", "user_request", "sensitive", "model_flag")
VALID_TICKET_STATUSES = ("open", "in_review", "resolved")
VALID_ACTOR_ROLES = ("student", "staff", "admin", "system")
VALID_EVENT_TYPES = ("created", "reply", "status_change")
VALID_SAVED_REC_STATUSES = ("saved", "applied", "dismissed")
VALID_FEEDBACK_VALUES = ("up", "down")
VALID_USER_ROLES = ("student", "staff", "admin")


def utc_now_iso() -> str:
    """Return the current UTC timestamp formatted as ISO-8601 text."""
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class Document(Base):
    """Uploaded institutional PDF document metadata."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "category IN ('general','scholarship','procedure','support','resource','faq')",
            name="ck_documents_category",
        ),
        CheckConstraint(
            "status IN ('active','archived','draft','failed')",
            name="ck_documents_status",
        ),
    )

    doc_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="general")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    uploaded_by: Mapped[str] = mapped_column(String(128), nullable=False, default="admin")
    uploaded_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)
    published_at: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Chunk(Base):
    """Text chunk extracted from a PDF page and mirrored in ChromaDB."""

    __tablename__ = "chunks"

    chunk_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    doc_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("documents.doc_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    page: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="", index=True)
    embed_model: Mapped[str] = mapped_column(String(128), nullable=False, default="")

    document: Mapped["Document"] = relationship(back_populates="chunks")


class StudentProfile(Base):
    """Opt-in student profile ('My Space') identified by hashed access code."""

    __tablename__ = "student_profiles"

    student_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    access_code_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    degree_level: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    income_bracket: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    interests: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)

    saved_recommendations: Mapped[list["SavedRecommendation"]] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    tickets: Mapped[list["Ticket"]] = relationship(back_populates="student")
    checklists: Mapped[list["Checklist"]] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Ticket(Base):
    """Escalated student query tracked by staff and students."""

    __tablename__ = "tickets"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('low_confidence','user_request','sensitive','model_flag')",
            name="ck_tickets_reason",
        ),
        CheckConstraint(
            "status IN ('open','in_review','resolved')",
            name="ck_tickets_status",
        ),
    )

    ticket_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    public_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    student_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("student_profiles.student_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    contact: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    question: Mapped[str] = mapped_column(Text, nullable=False)
    question_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sources_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    reason: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open", index=True)
    assignee: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)
    resolved_at: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    student: Mapped[Optional["StudentProfile"]] = relationship(back_populates="tickets")
    events: Mapped[list["TicketEvent"]] = relationship(
        back_populates="ticket",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TicketEvent.created_at",
    )


class TicketEvent(Base):
    """Immutable audit timeline entry for a ticket."""

    __tablename__ = "ticket_events"
    __table_args__ = (
        CheckConstraint(
            "actor_role IN ('student','staff','admin','system')",
            name="ck_ticket_events_actor_role",
        ),
        CheckConstraint(
            "event_type IN ('created','reply','status_change')",
            name="ck_ticket_events_event_type",
        ),
    )

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ticket_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("tickets.ticket_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_role: Mapped[str] = mapped_column(String(16), nullable=False)
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)

    ticket: Mapped["Ticket"] = relationship(back_populates="events")


class Scholarship(Base):
    """Verified scholarship entry. Usable only when ``verified_by`` is set."""

    __tablename__ = "scholarships"

    scholarship_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    provider: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    degree_levels: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    categories: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    states: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    max_family_income: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    min_marks_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    deadline: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    apply_url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    source_doc_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("documents.doc_id", ondelete="SET NULL"),
        nullable=True,
    )
    source_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    verified_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    verified_at: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    needs_reverification: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class SavedRecommendation(Base):
    """Student's saved/applied/dismissed status for a scholarship."""

    __tablename__ = "saved_recommendations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('saved','applied','dismissed')",
            name="ck_saved_recommendations_status",
        ),
    )

    student_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("student_profiles.student_id", ondelete="CASCADE"),
        primary_key=True,
    )
    scholarship_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("scholarships.scholarship_id", ondelete="CASCADE"),
        primary_key=True,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="saved")
    saved_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)

    student: Mapped["StudentProfile"] = relationship(back_populates="saved_recommendations")


class FaqEntry(Base):
    """Staff-written, verified simple-language FAQ entry (indexed as faq:{faq_id}:v1:0)."""

    __tablename__ = "faq_entries"

    faq_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en", index=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer_simple: Mapped[str] = mapped_column(Text, nullable=False)
    source_doc_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("documents.doc_id", ondelete="SET NULL"),
        nullable=True,
    )
    source_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    verified_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    verified_at: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    needs_reverification: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class ChecklistTemplate(Base):
    """Staff-authored reusable checklist template for institutional procedures."""

    __tablename__ = "checklist_templates"

    template_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    topic: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    deadline_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_by: Mapped[str] = mapped_column(String(128), nullable=False, default="admin")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)
    needs_reverification: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    items: Mapped[list["ChecklistTemplateItem"]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ChecklistTemplateItem.position",
    )


class ChecklistTemplateItem(Base):
    """Single step inside a staff-authored checklist template."""

    __tablename__ = "checklist_template_items"

    item_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    template_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("checklist_templates.template_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    task: Mapped[str] = mapped_column(Text, nullable=False)
    required_doc: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    source_doc_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("documents.doc_id", ondelete="SET NULL"),
        nullable=True,
    )
    source_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    template: Mapped["ChecklistTemplate"] = relationship(back_populates="items")


class Checklist(Base):
    """Student-owned checklist copied from a template or generated from verified sources."""

    __tablename__ = "checklists"

    checklist_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    student_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("student_profiles.student_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    topic: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    sources_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)

    student: Mapped[Optional["StudentProfile"]] = relationship(back_populates="checklists")
    items: Mapped[list["ChecklistItem"]] = relationship(
        back_populates="checklist",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ChecklistItem.position",
    )


class ChecklistItem(Base):
    """Individual tickable task inside a student checklist."""

    __tablename__ = "checklist_items"

    item_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    checklist_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("checklists.checklist_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    task: Mapped[str] = mapped_column(Text, nullable=False)
    required_doc: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    done_at: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    checklist: Mapped["Checklist"] = relationship(back_populates="items")


class ChatLog(Base):
    """PII-redacted telemetry log for retrieval quality and staff gap analysis."""

    __tablename__ = "chat_logs"
    __table_args__ = (
        CheckConstraint(
            "feedback IS NULL OR feedback IN ('up','down')",
            name="ck_chat_logs_feedback",
        ),
    )

    log_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    question_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    question_en_redacted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    detected_language: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown")
    translation_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="off")
    profile: Mapped[str] = mapped_column(String(16), nullable=False, default="lite")
    answerable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    top_distance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    chunk_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_in: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    feedback: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)


class User(Base):
    """Server-stage authenticated user account (email, Argon2id hash, role)."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('student','staff','admin')",
            name="ck_users_role",
        ),
    )

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="student")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)


class DocumentVersion(Base):
    """Tracked draft, active, archived, or failed version of an institutional document."""

    __tablename__ = "document_versions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','active','archived','failed')",
            name="ck_document_versions_status",
        ),
    )

    version_id: Mapped[str] = mapped_column(String(96), primary_key=True)
    doc_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("documents.doc_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="general")
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft", index=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    page_hashes_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    stored_path: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reused_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedded_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    scanned_pages_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    flagged_chunks_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    change_summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    canary_results_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    uploaded_by: Mapped[str] = mapped_column(String(128), nullable=False, default="admin")
    published_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)
    published_at: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    archived_at: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)


class IngestJob(Base):
    """Background draft ingestion job with progress and status."""

    __tablename__ = "ingest_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','processing','ready','failed')",
            name="ck_ingest_jobs_status",
        ),
    )

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued", index=True)
    progress_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    message: Mapped[str] = mapped_column(String(512), nullable=False, default="Queued")
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reused_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedded_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False, default="admin")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)
    started_at: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    finished_at: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)


class AuditLog(Base):
    """Immutable audit log for document publishes, rollbacks, overrides, and deletions."""

    __tablename__ = "audit_logs"

    audit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    doc_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=utc_now_iso)
