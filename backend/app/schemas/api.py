"""Pydantic v2 request and response schemas for the FastAPI server stage."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    error: ErrorDetail


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class AccessCodeLoginRequest(BaseModel):
    access_code: str = Field(min_length=4, max_length=256)


class StudentProfileCreateRequest(BaseModel):
    language: str = "en"
    degree_level: str = ""
    category: str = ""
    state: str = ""
    income_bracket: float | None = None
    interests: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    ui_language: str = "en"
    category: str | None = None
    session_id: str = "anonymous"
    explain_simpler: bool = False


class FeedbackRequest(BaseModel):
    log_id: str = Field(min_length=1, max_length=64)
    feedback: Literal["up", "down"]


class TicketCreateRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    reason: Literal["low_confidence", "user_request", "sensitive", "model_flag"] = "user_request"
    language: str = "en"
    contact: str = ""
    ai_answer: str | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)


class ReplyRequest(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class StaffTicketUpdateRequest(BaseModel):
    reply_body: str | None = None
    new_status: Literal["open", "in_review", "resolved"] | None = None
    assignee: str | None = None


class RecommendationStatusRequest(BaseModel):
    status: Literal["saved", "applied", "dismissed"]


class ScholarshipCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=256)
    provider: str = ""
    description: str = ""
    degree_levels: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    states: list[str] = Field(default_factory=list)
    max_family_income: float | None = None
    min_marks_pct: float | None = None
    deadline: str | None = None
    apply_url: str = ""
    source_doc_id: str | None = None
    source_page: int | None = None
    verified_by: str | None = None


class FaqCreateRequest(BaseModel):
    language: str = "en"
    question: str = Field(min_length=1, max_length=1000)
    answer_simple: str = Field(min_length=1, max_length=2000)
    source_doc_id: str | None = None
    source_page: int | None = None
    verified_by: str | None = None


class ChecklistTemplateCreateRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=256)
    deadline_note: str = ""
    items: list[dict[str, Any]] = Field(min_length=1)


class ChecklistToggleRequest(BaseModel):
    done: bool


class ChecklistGenerateRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=300)
    language: str = "en"
