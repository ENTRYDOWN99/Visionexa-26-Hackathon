"""Unified RAG pipeline parameterized by PROFILE (single pipeline, no duplication).

Flow in ``answer(question, ui_language, category, ...)``:
1. Safety: control-character strip, ``MAX_QUESTION_CHARS`` cap, sensitive-keyword
   screen on original text (and English text when translation is active), and
   injection-phrase flag. Sensitive match escalates immediately and attaches
   ``EMERGENCY_CONTACT``.
2. Translation hook (``lite_plus`` and above, when ``TRANSLATION_MODE != 'off'``).
3. Embed query, apply allow-listed Chroma ``where`` filter (never raw client JSON),
   retrieve ``TOP_K_RETRIEVE``, drop chunks beyond ``MAX_DISTANCE``, keep ``TOP_K_USE``.
4. If no chunks remain: unanswerable, offer a ticket (``reason='low_confidence'``).
5. Profile branch (single place):
   - ``lite``: return top verified chunks as ``"Original text"`` with filename, page,
     and snippet. No LLM is ever called.
   - ``lite_plus`` / ``standard``: structured generation hook (Milestone 6) followed
     by server verification of cited chunk IDs and numeric grounding; ANY failure
     discards generated text and falls back to the ``lite`` extractive output.
6. Log PII-redacted query and telemetry to ``chat_logs``.

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.embeddings import Embedder
from app.core.llm import LLMClient
from app.core.safety import (
    InputValidationError,
    check_sensitive_keywords,
    detect_injection_phrase,
    redact_pii,
    validate_question,
)
from app.core.vectorstore import VectorStore
from app.db.models import VALID_CATEGORIES, VALID_FEEDBACK_VALUES, ChatLog, utc_now_iso

_NUMBER_RE = re.compile(r"\b\d+(?:,\d{3})*(?:\.\d+)?%?\b")
_SNIPPET_MAX_CHARS = 360


@dataclass(frozen=True)
class SourceRef:
    """Verified source citation attached to an answer."""

    chunk_id: str
    filename: str
    page: int
    snippet: str
    distance: float
    category: str
    language: str
    label: str = "Original text"


@dataclass(frozen=True)
class VerificationResult:
    """Server-side citation and numeric grounding check result."""

    ok: bool
    valid_chunk_ids: tuple[str, ...]
    rejected_chunk_ids: tuple[str, ...] = ()
    ungrounded_numbers: tuple[str, ...] = ()
    error: str | None = None


@dataclass(frozen=True)
class AnswerResponse:
    """Normalized response returned by ``answer(...)`` across all profiles."""

    answer: str | None
    passages: list[SourceRef]
    sources: list[SourceRef]
    answerable: bool
    needs_human: bool
    escalation_reason: str | None  # "low_confidence" | "sensitive" | "model_flag" | None
    emergency_contact: str | None
    sensitive_categories: tuple[str, ...]
    profile: str
    mode: str  # "extractive" | "generated" | "escalation"
    log_id: str
    top_distance: float | None
    fallback_used: bool = False
    injection_flagged: bool = False
    follow_up: str | None = None
    warnings: tuple[str, ...] = field(default_factory=tuple)


def build_where_filter(category: str | None) -> dict[str, Any] | None:
    """Build an allow-listed Chroma ``where`` filter. Never accepts raw client JSON."""
    if category is None or category == "" or category == "all":
        return None
    if not isinstance(category, str) or category not in VALID_CATEGORIES:
        raise InputValidationError(
            f"Invalid category filter {category!r}. Allowed values: {VALID_CATEGORIES}."
        )
    return {"category": category}


def verify_cited_chunk_ids(
    cited_chunk_ids: list[str] | tuple[str, ...],
    retrieved_chunk_ids: set[str],
) -> tuple[list[str], list[str]]:
    """Split cited chunk IDs into retrieved (valid) and unretrieved (rejected)."""
    valid: list[str] = []
    rejected: list[str] = []
    seen: set[str] = set()
    for cid in cited_chunk_ids:
        if not isinstance(cid, str) or cid in seen:
            continue
        seen.add(cid)
        if cid in retrieved_chunk_ids:
            valid.append(cid)
        else:
            rejected.append(cid)
    return valid, rejected


def _normalize_number_token(token: str) -> str:
    return token.replace(",", "").rstrip("%")


def extract_numbers(text: str) -> list[str]:
    """Extract normalized numeric tokens (integers, decimals, percentages) from text."""
    return [_normalize_number_token(m.group(0)) for m in _NUMBER_RE.finditer(text)]


def verify_generated_answer(
    generated_answer: str,
    cited_chunk_ids: list[str],
    retrieved_hits: dict[str, dict[str, Any]],
) -> VerificationResult:
    """Verify citations and numeric grounding for generated (lite_plus+) answers.

    Rules (fail closed):
    - Every cited chunk ID MUST have been retrieved in this turn.
    - At least one valid cited chunk ID MUST be present.
    - Every number appearing in ``generated_answer`` MUST appear in at least one
      cited chunk's text.
    """
    valid_ids, rejected_ids = verify_cited_chunk_ids(
        cited_chunk_ids,
        set(retrieved_hits.keys()),
    )
    if rejected_ids:
        return VerificationResult(
            ok=False,
            valid_chunk_ids=tuple(valid_ids),
            rejected_chunk_ids=tuple(rejected_ids),
            error=f"Rejected unretrieved chunk ID(s): {rejected_ids}",
        )
    if not valid_ids:
        return VerificationResult(
            ok=False,
            valid_chunk_ids=(),
            error="Generated answer cited no valid retrieved chunks.",
        )

    cited_text = "\n".join(str(retrieved_hits[cid].get("document", "")) for cid in valid_ids)
    allowed_numbers = set(extract_numbers(cited_text))
    answer_numbers = extract_numbers(generated_answer)
    ungrounded = sorted({num for num in answer_numbers if num not in allowed_numbers})
    if ungrounded:
        return VerificationResult(
            ok=False,
            valid_chunk_ids=tuple(valid_ids),
            ungrounded_numbers=tuple(ungrounded),
            error=f"Generated answer contains ungrounded number(s): {ungrounded}",
        )

    return VerificationResult(ok=True, valid_chunk_ids=tuple(valid_ids))


def _hit_to_source(hit: dict[str, Any]) -> SourceRef:
    meta = hit.get("metadata") or {}
    raw_doc = str(hit.get("document") or "").strip()
    snippet = raw_doc[:_SNIPPET_MAX_CHARS]
    if len(raw_doc) > _SNIPPET_MAX_CHARS:
        snippet = snippet.rstrip() + "…"
    return SourceRef(
        chunk_id=str(hit["chunk_id"]),
        filename=str(meta.get("filename") or "unknown.pdf"),
        page=int(meta.get("page") or 0),
        snippet=snippet,
        distance=float(hit["distance"]),
        category=str(meta.get("category") or "general"),
        language=str(meta.get("language") or "unknown"),
        label="Original text",
    )


def _write_chat_log(
    *,
    session: Session,
    session_id: str,
    question: str,
    question_en: str | None,
    detected_language: str,
    translation_mode: str,
    profile: str,
    answerable: bool,
    top_distance: float | None,
    chunk_ids: list[str],
    latency_ms: int,
    tokens_in: int = 0,
    tokens_out: int = 0,
) -> str:
    log_id = uuid.uuid4().hex[:16]
    row = ChatLog(
        log_id=log_id,
        session_id=session_id,
        question_redacted=redact_pii(question) or "",
        question_en_redacted=redact_pii(question_en),
        detected_language=detected_language,
        translation_mode=translation_mode,
        profile=profile,
        answerable=answerable,
        top_distance=top_distance,
        chunk_ids_json=json.dumps(chunk_ids),
        latency_ms=latency_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        feedback=None,
        created_at=utc_now_iso(),
    )
    session.add(row)
    session.commit()
    return log_id


def answer(
    question: str,
    ui_language: str = "en",
    category: str | None = None,
    *,
    session: Session,
    vectorstore: VectorStore,
    embedder: Embedder,
    llm_client: LLMClient | None = None,
    settings: Settings | None = None,
    session_id: str = "anonymous",
    question_en: str | None = None,
    detected_language: str | None = None,
    translation_mode: str | None = None,
) -> AnswerResponse:
    """Run the unified RAG pipeline and return a verified, logged ``AnswerResponse``."""
    t0 = time.perf_counter()
    cfg = settings or get_settings()
    active_profile = cfg.profile
    active_translation = translation_mode or cfg.translation_mode
    if active_profile == "lite":
        active_translation = "off"

    # 1. Safety: sanitize, enforce length cap, detect injection, screen sensitive keywords.
    clean_question = validate_question(question, max_chars=cfg.max_question_chars)
    clean_question_en = validate_question(question_en, max_chars=cfg.max_question_chars) if question_en else None
    where_filter = build_where_filter(category)
    lang = (detected_language or ui_language or "unknown").strip() or "unknown"
    injection_flagged = detect_injection_phrase(clean_question) or (
        bool(clean_question_en) and detect_injection_phrase(clean_question_en)
    )

    sensitive = check_sensitive_keywords(clean_question, clean_question_en)
    if sensitive.matched:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        log_id = _write_chat_log(
            session=session,
            session_id=session_id,
            question=clean_question,
            question_en=clean_question_en,
            detected_language=lang,
            translation_mode=active_translation,
            profile=active_profile,
            answerable=False,
            top_distance=None,
            chunk_ids=[],
            latency_ms=latency_ms,
        )
        contact_line = (
            f" Emergency / support contact: {cfg.emergency_contact}."
            if cfg.emergency_contact
            else ""
        )
        message = (
            "This looks like a sensitive matter that should be handled directly by human staff."
            f"{contact_line} Please use 'Talk to staff' to open a priority ticket."
        )
        return AnswerResponse(
            answer=message,
            passages=[],
            sources=[],
            answerable=False,
            needs_human=True,
            escalation_reason="sensitive",
            emergency_contact=cfg.emergency_contact or None,
            sensitive_categories=sensitive.categories,
            profile=active_profile,
            mode="escalation",
            log_id=log_id,
            top_distance=None,
            injection_flagged=injection_flagged,
        )

    # 2. (lite_plus+ only, TRANSLATION_MODE != 'off') translation hook added in Milestone 6.
    retrieval_query = clean_question_en if (active_profile != "lite" and clean_question_en) else clean_question

    # 3. Vector retrieval with allow-listed metadata filter + MAX_DISTANCE cutoff.
    query_vec = embedder.embed_query(retrieval_query)
    raw_hits = vectorstore.query(
        query_embedding=query_vec,
        n_results=cfg.top_k_retrieve,
        where=where_filter,
    )
    top_distance = raw_hits[0]["distance"] if raw_hits else None
    kept_hits = [hit for hit in raw_hits if hit["distance"] <= cfg.max_distance][: cfg.top_k_use]
    kept_chunk_ids = [str(hit["chunk_id"]) for hit in kept_hits]

    # 4. No chunk within MAX_DISTANCE -> unanswerable, offer ticket.
    if not kept_hits:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        log_id = _write_chat_log(
            session=session,
            session_id=session_id,
            question=clean_question,
            question_en=clean_question_en,
            detected_language=lang,
            translation_mode=active_translation,
            profile=active_profile,
            answerable=False,
            top_distance=top_distance,
            chunk_ids=[],
            latency_ms=latency_ms,
        )
        return AnswerResponse(
            answer=(
                "I could not find a matching passage in the verified institutional documents. "
                "You can create a ticket with 'Talk to staff' for help."
            ),
            passages=[],
            sources=[],
            answerable=False,
            needs_human=True,
            escalation_reason="low_confidence",
            emergency_contact=None,
            sensitive_categories=(),
            profile=active_profile,
            mode="escalation",
            log_id=log_id,
            top_distance=top_distance,
            injection_flagged=injection_flagged,
        )

    # 5. Profile branch (single location in pipeline).
    sources = [_hit_to_source(hit) for hit in kept_hits]
    warnings: list[str] = []
    if injection_flagged:
        warnings.append("Query contained instruction-like text and was treated strictly as data.")

    fallback_used = False
    mode = "extractive"
    generated_text: str | None = None
    tokens_in = 0
    tokens_out = 0

    if active_profile != "lite":
        # Structured LLM generation for lite_plus / standard is wired in Milestone 6.
        # Keep fail-closed fallback to lite extractive output whenever no client/backend is enabled.
        fallback_used = True
        warnings.append(
            f"Profile '{active_profile}' LLM generation is not enabled yet; showing verified Original text passages."
        )

    latency_ms = int((time.perf_counter() - t0) * 1000)
    log_id = _write_chat_log(
        session=session,
        session_id=session_id,
        question=clean_question,
        question_en=clean_question_en,
        detected_language=lang,
        translation_mode=active_translation,
        profile=active_profile,
        answerable=True,
        top_distance=top_distance,
        chunk_ids=kept_chunk_ids,
        latency_ms=latency_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
    )

    return AnswerResponse(
        answer=generated_text,
        passages=sources,
        sources=sources,
        answerable=True,
        needs_human=False,
        escalation_reason=None,
        emergency_contact=None,
        sensitive_categories=(),
        profile=active_profile,
        mode=mode,
        log_id=log_id,
        top_distance=top_distance,
        fallback_used=fallback_used,
        injection_flagged=injection_flagged,
        warnings=tuple(warnings),
    )


def record_feedback(log_id: str, feedback: str, *, session: Session) -> bool:
    """Record thumbs-up/down feedback on an existing ``chat_logs`` row."""
    if feedback not in VALID_FEEDBACK_VALUES:
        raise InputValidationError(
            f"Invalid feedback {feedback!r}. Allowed values: {VALID_FEEDBACK_VALUES}."
        )
    row = session.get(ChatLog, log_id)
    if row is None:
        return False
    row.feedback = feedback
    session.commit()
    return True
