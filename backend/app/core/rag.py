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
from app.core.hybrid import (
    bm25_search,
    detect_requested_semesters,
    doc_contains_semester,
    expand_academic_query,
    rrf_fuse,
)
from app.core.llm import LLMBackendError, LLMClient, create_llm_client
from app.core.prompts import SYSTEM_EXPLAIN_SIMPLER, SYSTEM_RAG_JSON, build_rag_user_prompt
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

_GREETING_RE = re.compile(
    r"^\s*(?:hi+|hello+|hey+|hlo+|yo|good\s+(?:morning|afternoon|evening)|"
    r"namaste|namaskar|hola|hii+|heyy+|"
    r"नमस्ते|नमस्कार|हॅलो|हेलो|हाय)[!.,?\s]*$",
    re.IGNORECASE,
)
_THANKS_RE = re.compile(
    r"^\s*(?:thanks?|thank\s+you(?:\s+(?:so|very)\s+much)?|ty|thx|"
    r"dhanyawad|shukriya|धन्यवाद|शुक्रिया|आभार)[!.,?\s]*$",
    re.IGNORECASE,
)
_BYE_RE = re.compile(
    r"^\s*(?:bye+|goodbye|see\s+you|alvida|अलविदा|बाय)[!.,?\s]*$",
    re.IGNORECASE,
)

_GREETING_REPLIES: dict[str, str] = {
    "en": (
        "Hello! I'm your institutional student assistant. "
        "Ask me anything about your syllabus, exams, credits, grading, scholarships, or college procedures."
    ),
    "hi": (
        "नमस्ते! मैं आपका कॉलेज छात्र सहायक हूँ। "
        "आप मुझसे पाठ्यक्रम, परीक्षा, क्रेडिट, ग्रेडिंग, छात्रवृत्ति या कॉलेज प्रक्रियाओं के बारे में पूछ सकते हैं।"
    ),
    "mr": (
        "नमस्कार! मी तुमचा कॉलेज विद्यार्थी सहाय्यक आहे. "
        "तुम्ही मला अभ्यासक्रम, परीक्षा, क्रेडिट्स, ग्रेडिंग, शिष्यवृत्ती किंवा कॉलेज प्रक्रियांबाबत विचारू शकता."
    ),
    "hinglish": (
        "Hello! Main aapka college student assistant hoon. "
        "Aap mujhse syllabus, exams, credits, grading, scholarships ya college procedures ke baare mein pooch sakte hain."
    ),
}

_THANKS_REPLIES: dict[str, str] = {
    "en": "You're welcome! Let me know if you have any other questions about your courses or college procedures.",
    "hi": "आपका स्वागत है! अगर पाठ्यक्रम या कॉलेज प्रक्रियाओं से जुड़ा कोई और प्रश्न हो तो ज़रूर पूछें।",
    "mr": "तुमचे स्वागत आहे! अभ्यासक्रम किंवा कॉलेज प्रक्रियांबाबत आणखी काही प्रश्न असल्यास नक्की विचारा.",
    "hinglish": "You're welcome! Syllabus ya college procedures ke baare mein koi aur question ho to zaroor poochiye.",
}

_BYE_REPLIES: dict[str, str] = {
    "en": "Goodbye! Feel free to come back anytime you need help.",
    "hi": "अलविदा! जब भी सहायता चाहिए, कभी भी वापस पूछें।",
    "mr": "निरोप! मदतीची गरज असेल तेव्हा केव्हाही परत विचारा.",
    "hinglish": "Bye! Jab bhi help chahiye ho, kabhi bhi pooch sakte hain.",
}


def _match_small_talk(text: str, lang: str) -> str | None:
    key = lang.strip().lower()
    if _GREETING_RE.match(text):
        return _GREETING_REPLIES.get(key, _GREETING_REPLIES["en"])
    if _THANKS_RE.match(text):
        return _THANKS_REPLIES.get(key, _THANKS_REPLIES["en"])
    if _BYE_RE.match(text):
        return _BYE_REPLIES.get(key, _BYE_REPLIES["en"])
    return None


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
    published_at: str | None = None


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
    confidence: str = "high"  # "high" | "low" | "none"
    warnings: tuple[str, ...] = field(default_factory=tuple)


def build_where_filter(category: str | None, *, state: str = "active") -> dict[str, Any]:
    """Build an allow-listed Chroma ``where`` filter that ALWAYS enforces ``state``.

    Student searches always pass ``state='active'`` so draft or archived vectors
    are never returned. Never accepts raw client JSON.
    """
    if state not in ("active", "draft"):
        raise InputValidationError(f"Invalid vector state filter {state!r}.")
    if category is None or category == "" or category == "all":
        return {"state": state}
    if not isinstance(category, str) or category not in VALID_CATEGORIES:
        raise InputValidationError(
            f"Invalid category filter {category!r}. Allowed values: {VALID_CATEGORIES}."
        )
    return {"$and": [{"state": state}, {"category": category}]}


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
        published_at=str(meta.get("published_at") or meta.get("uploaded_at") or "") or None,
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
    explain_simpler: bool = False,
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

    # 1b. Standalone greetings / thanks / bye get an instant friendly reply (no LLM/DB search).
    small_talk = _match_small_talk(clean_question, lang)
    if small_talk is not None:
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
            top_distance=None,
            chunk_ids=[],
            latency_ms=latency_ms,
        )
        return AnswerResponse(
            answer=small_talk,
            passages=[],
            sources=[],
            answerable=True,
            needs_human=False,
            escalation_reason=None,
            emergency_contact=None,
            sensitive_categories=(),
            profile=active_profile,
            mode="greeting",
            log_id=log_id,
            top_distance=None,
            confidence="high",
        )

    # 2. (lite_plus+ only, TRANSLATION_MODE != 'off') translation hook added in Milestone 6.
    base_query = clean_question_en if (active_profile != "lite" and clean_question_en) else clean_question
    retrieval_query = expand_academic_query(base_query)

    # 3. Hybrid retrieval: dense cosine vector search + BM25 lexical search fused with RRF.
    query_vec = embedder.embed_query(retrieval_query)
    raw_hits = vectorstore.query(
        query_embedding=query_vec,
        n_results=max(cfg.top_k_retrieve, 12),
        where=where_filter,
    )

    # Fetch active corpus slice for zero-dependency BM25 + semester scope verification.
    active_records: list[dict[str, Any]] = []
    try:
        raw_corpus = vectorstore.collection.get(
            where=where_filter,
            include=["documents", "metadatas"],
        )
        c_ids = raw_corpus.get("ids") or []
        c_docs = raw_corpus.get("documents") or []
        c_metas = raw_corpus.get("metadatas") or []
        for cid, doc, meta in zip(c_ids, c_docs, c_metas):
            active_records.append(
                {
                    "chunk_id": cid,
                    "document": doc or "",
                    "metadata": meta or {},
                    "distance": cfg.max_distance,
                }
            )
    except Exception:
        active_records = []

    # Guard: if the student explicitly asks about a semester (e.g. SEM 1) not present in
    # ANY active document, refuse cleanly instead of returning a wrong semester.
    requested_sems = detect_requested_semesters(base_query)
    if requested_sems and active_records:
        missing_all = all(
            not any(doc_contains_semester(str(rec.get("document") or ""), sem) for rec in active_records)
            for sem in requested_sems
        )
        if missing_all:
            top_distance = raw_hits[0]["distance"] if raw_hits else None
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
            sems_str = ", ".join(str(s) for s in sorted(requested_sems))
            return AnswerResponse(
                answer=(
                    f"Information for Semester {sems_str} is not available in the currently published documents. "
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
                confidence="none",
            )

    dense_by_id = {str(h["chunk_id"]): h for h in raw_hits}
    sparse_hits = bm25_search(retrieval_query, active_records, top_n=12) if active_records else []
    fused_hits = rrf_fuse(raw_hits, sparse_hits, top_n=max(cfg.top_k_retrieve, 10), dense_by_id=dense_by_id)

    top_distance = raw_hits[0]["distance"] if raw_hits else None
    dense_within_cutoff = [hit for hit in raw_hits if hit["distance"] <= cfg.max_distance]
    kept_hits: list[dict[str, Any]] = []
    for hit in fused_hits:
        cid = str(hit["chunk_id"])
        # Keep any fused candidate that is within MAX_DISTANCE, OR a top-3 BM25 exact table match
        # when dense retrieval also found a related document near the cutoff.
        is_dense_ok = cid in dense_by_id and dense_by_id[cid]["distance"] <= cfg.max_distance
        is_strong_sparse = (
            bool(sparse_hits)
            and cid in {str(s["chunk_id"]) for s in sparse_hits[:3]}
            and bool(dense_within_cutoff)
        )
        if is_dense_ok or is_strong_sparse:
            kept_hits.append(hit)
        if len(kept_hits) >= cfg.top_k_use:
            break

    # If the student explicitly asked for a semester that IS in the corpus, ensure its
    # table/header chunk is never starved out by prose pages.
    if requested_sems and active_records:
        table_boost = [
            s
            for s in sparse_hits
            if any(doc_contains_semester(str(s.get("document") or ""), sem) for sem in requested_sems)
            and "|" in str(s.get("document") or "")
        ]
        existing_ids = {str(h["chunk_id"]) for h in kept_hits}
        for tb in table_boost[:2]:
            if str(tb["chunk_id"]) not in existing_ids:
                kept_hits.insert(0, tb)
                existing_ids.add(str(tb["chunk_id"]))
        kept_hits = kept_hits[: cfg.top_k_use]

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
            confidence="none",
        )

    # 5. Profile branch (single location in pipeline).
    sources = [_hit_to_source(hit) for hit in kept_hits]
    warnings: list[str] = []
    if injection_flagged:
        warnings.append("Query contained instruction-like text and was treated strictly as data.")

    # Two-level distance policy: <= CONFIDENT_DISTANCE is high confidence;
    # between CONFIDENT_DISTANCE and MAX_DISTANCE is answerable with low-confidence notice.
    is_low_confidence = (
        top_distance is not None
        and top_distance > cfg.confident_distance
    )
    confidence = "low" if is_low_confidence else "high"
    needs_human = is_low_confidence
    if is_low_confidence:
        warnings.append(
            "Not sure about this match — please check with staff or use 'Talk to staff' to open a ticket."
        )

    fallback_used = False
    mode = "extractive"
    generated_text: str | None = None
    follow_up: str | None = None
    tokens_in = 0
    tokens_out = 0

    if active_profile != "lite":
        client = llm_client
        if client is None and cfg.llm_backend != "none":
            try:
                client = create_llm_client(cfg)
            except LLMBackendError as exc:
                fallback_used = True
                warnings.append(f"LLM unavailable ({exc}); showing verified Original text passages.")

        if client is None or client.backend_name == "none":
            if not fallback_used:
                fallback_used = True
                warnings.append(
                    f"Profile '{active_profile}' LLM backend is not enabled; showing verified Original text passages."
                )
        else:
            hits_by_id = {str(h["chunk_id"]): h for h in kept_hits}
            sys_prompt = SYSTEM_EXPLAIN_SIMPLER if explain_simpler else SYSTEM_RAG_JSON
            user_prompt = build_rag_user_prompt(
                clean_question,
                kept_hits,
                target_language=ui_language or "en",
            )
            try:
                llm_resp = client.generate(
                    sys_prompt,
                    user_prompt,
                    timeout_s=cfg.generation_timeout_s,
                )
                tokens_in = llm_resp.tokens_in
                tokens_out = llm_resp.tokens_out

                raw_text = llm_resp.text.strip()
                if raw_text.startswith("```"):
                    raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE).strip()
                parsed = json.loads(raw_text)
                if not isinstance(parsed, dict):
                    raise ValueError("LLM JSON output must be an object.")

                cand_answerable = bool(parsed.get("answerable", False))
                cand_answer = str(parsed.get("answer") or "").strip()
                cand_cids = parsed.get("used_chunk_ids") or []
                cand_follow_up = parsed.get("follow_up")
                cand_needs_human = bool(parsed.get("needs_human", False))

                if not cand_answerable:
                    needs_human = True
                    fallback_used = True
                    warnings.append(
                        "The assistant determined the retrieved passages may not fully answer this question; "
                        "showing Original text passages for review."
                    )
                else:
                    if not isinstance(cand_cids, list):
                        raise ValueError("used_chunk_ids must be a list.")
                    ver = verify_generated_answer(cand_answer, cand_cids, hits_by_id)
                    if not ver.ok:
                        fallback_used = True
                        warnings.append(
                            f"Generated answer failed grounding verification ({ver.error}); "
                            "showing verified Original text passages instead."
                        )
                    else:
                        generated_text = cand_answer
                        mode = "generated"
                        needs_human = is_low_confidence or cand_needs_human
                        follow_up = (
                            str(cand_follow_up).strip()
                            if isinstance(cand_follow_up, str) and cand_follow_up.strip()
                            else None
                        )
                        sources = [_hit_to_source(hits_by_id[cid]) for cid in ver.valid_chunk_ids]
            except (LLMBackendError, json.JSONDecodeError, ValueError, TypeError) as exc:
                fallback_used = True
                warnings.append(
                    f"LLM generation failed ({exc}); showing verified Original text passages."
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
        needs_human=needs_human,
        escalation_reason="low_confidence" if is_low_confidence else None,
        emergency_contact=None,
        sensitive_categories=(),
        profile=active_profile,
        mode=mode,
        log_id=log_id,
        top_distance=top_distance,
        fallback_used=fallback_used,
        injection_flagged=injection_flagged,
        follow_up=follow_up,
        confidence=confidence,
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
