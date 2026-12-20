"""Lightweight zero-dependency hybrid retrieval helpers (BM25 + RRF + academic expansion).

Solves common student query failure modes without extra packages or LLM latency:
- Roman <-> Arabic semester mismatches (``sem 4`` <-> ``Sem IV`` / ``| IV |``).
- University abbreviations and Hinglish phrasing (``CO``, ``SGPI``, ``papers``, ``subjects``).
- Pipe-heavy Markdown tables where pure dense embeddings miss exact column tokens.
- Combines dense cosine hits with BM25 lexical hits via Reciprocal Rank Fusion (RRF).

Constraint: must NOT import streamlit or fastapi.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

# Stopwords excluded from BM25 scoring so rare academic tokens drive precision.
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
        "for", "from", "get", "give", "hai", "hain", "how", "i", "in", "is",
        "it", "ka", "ke", "ki", "ko", "kya", "list", "me", "mein", "my", "of",
        "on", "or", "se", "should", "tell", "that", "the", "this", "to", "what",
        "when", "where", "which", "who", "will", "with", "you", "your",
        "kitna", "kitne", "kitni", "kaunse", "kaun", "batao", "bataiye", "liye",
        "chahiye", "hota", "hoti", "hote",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9\u0900-\u097f]+", re.IGNORECASE)

_ROMAN_TO_INT = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}
_INT_TO_ROMAN = {v: k.upper() for k, v in _ROMAN_TO_INT.items()}

# Matches "sem 4", "semester iv", "sem. III", "4th sem", etc.
_SEM_AFTER_RE = re.compile(
    r"\b(?:sem(?:ester)?)\.?\s*(?P<val>viii|vii|vi|iv|v|iii|ii|i|[1-8])\b",
    re.IGNORECASE,
)
_SEM_BEFORE_RE = re.compile(
    r"\b(?P<val>[1-8])(?:st|nd|rd|th)\s+sem(?:ester)?\b",
    re.IGNORECASE,
)

# Domain synonym expansions (appended ONLY for retrieval, never shown to students).
_EXPANSION_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:subjects?|papers?|courses?|sub|padhai)\b", re.IGNORECASE), "credit structure Major Minor VSC SEC AEC subjects"),
    (re.compile(r"\bco(?:'?s|s)?\b", re.IGNORECASE), "Course Objectives CO"),
    (re.compile(r"\blo(?:'?s|s)?\b", re.IGNORECASE), "Learning Outcomes LO"),
    (re.compile(r"\bpo(?:'?s|s)?\b", re.IGNORECASE), "Program Outcomes PO"),
    (re.compile(r"\b(?:sgpa|sgpi)\b", re.IGNORECASE), "SGPI grade point"),
    (re.compile(r"\b(?:split|pattern|weightage|internal|external)\b", re.IGNORECASE), "Internal Continuous Assessment Semester End Examination 40 60"),
    (re.compile(r"\b(?:pass|passing|minimum|fail|kt|atkt|backlog)\b", re.IGNORECASE), "Standards of Passing minimum marks 40 percent"),
    (re.compile(r"\b(?:credits?|cr)\b", re.IGNORECASE), "Credits Cum Cr credit structure"),
    (re.compile(r"\b(?:marks?|total)\b", re.IGNORECASE), "marks assessment examination"),
    (re.compile(r"\bpractical\b", re.IGNORECASE), "Major Practical examination slip"),
    (re.compile(r"\bsyllabus|syllabi\b", re.IGNORECASE), "Title of Paper Module Course"),
]


def _tokenize(text: str) -> list[str]:
    tokens = [t.lower() for t in _TOKEN_RE.findall(text)]
    return [t for t in tokens if t not in _STOPWORDS and len(t) >= 1]


def detect_requested_semesters(query: str) -> set[int]:
    """Extract explicitly requested semester numbers (1-8) from a student query."""
    found: set[int] = set()
    for match in _SEM_AFTER_RE.finditer(query):
        raw = match.group("val").lower()
        found.add(int(raw) if raw.isdigit() else _ROMAN_TO_INT[raw])
    for match in _SEM_BEFORE_RE.finditer(query):
        found.add(int(match.group("val")))
    return found


def doc_contains_semester(text: str, sem: int) -> bool:
    """Return True if a chunk explicitly references semester ``sem`` (prose or table row)."""
    roman = _INT_TO_ROMAN.get(sem)
    if not roman:
        return False
    # Prose patterns: "Sem. IV", "Semester 4", "Sem III & IV", "Sem. - III"
    if re.search(rf"\bsem(?:ester)?\.?\s*[-–]?\s*(?:{sem}|{roman})\b", text, re.IGNORECASE):
        return True
    if re.search(rf"\bsem\.?\s*(?:iii|ii|i|iv|v|vi)\s*[&/,]\s*{roman}\b", text, re.IGNORECASE):
        return True
    # Markdown table cell pattern: "| IV |" or "| 5.0 | III |"
    if re.search(rf"\|\s*(?:{roman}|{sem})\s*\|", text):
        return True
    return False


def expand_academic_query(query: str) -> str:
    """Append normalized Roman/Arabic semesters and academic synonyms for retrieval."""
    additions: list[str] = []
    for sem in sorted(detect_requested_semesters(query)):
        roman = _INT_TO_ROMAN.get(sem)
        if roman:
            additions.append(f"Semester {roman} Sem {roman} {sem}")
            if sem in (3, 4):
                additions.append("Credit Structure Sem III & IV")

    for pattern, terms in _EXPANSION_RULES:
        if pattern.search(query):
            additions.append(terms)

    if not additions:
        return query
    return f"{query} " + " ".join(additions)


def bm25_search(
    query: str,
    records: list[dict[str, Any]],
    *,
    top_n: int = 12,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[dict[str, Any]]:
    """Rank candidate records using BM25 lexical scoring (pure Python, zero deps)."""
    if not records:
        return []
    q_tokens = _tokenize(query)
    if not q_tokens:
        return []

    doc_tokens: list[list[str]] = [_tokenize(str(r.get("document") or "")) for r in records]
    n_docs = len(records)
    avgdl = sum(len(toks) for toks in doc_tokens) / max(n_docs, 1)

    df: Counter[str] = Counter()
    tf_list: list[Counter[str]] = []
    for toks in doc_tokens:
        counts = Counter(toks)
        tf_list.append(counts)
        for tok in counts:
            df[tok] += 1

    requested_sems = detect_requested_semesters(query)
    scored: list[tuple[float, dict[str, Any]]] = []
    for rec, toks, tf in zip(records, doc_tokens, tf_list):
        if not toks:
            continue
        score = 0.0
        dl = len(toks)
        for qt in set(q_tokens):
            freq = tf.get(qt, 0)
            if freq == 0:
                continue
            doc_freq = df.get(qt, 0)
            idf = math.log(((n_docs - doc_freq + 0.5) / (doc_freq + 0.5)) + 1.0)
            denom = freq + k1 * (1.0 - b + b * (dl / max(avgdl, 1.0)))
            score += idf * ((freq * (k1 + 1.0)) / denom)

        if score <= 0.0:
            continue

        # Strong boost when a requested semester matches a structured table row or heading.
        if requested_sems:
            raw_doc = str(rec.get("document") or "")
            if any(doc_contains_semester(raw_doc, sem) for sem in requested_sems):
                score *= 1.6
            if "|" in raw_doc and ("credit" in raw_doc.lower() or "major" in raw_doc.lower()):
                score *= 1.3

        scored.append((score, rec))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [rec for _, rec in scored[:top_n]]


def rrf_fuse(
    dense_hits: list[dict[str, Any]],
    sparse_hits: list[dict[str, Any]],
    *,
    k: int = 60,
    top_n: int = 8,
    dense_by_id: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Fuse dense vector hits and BM25 lexical hits using Reciprocal Rank Fusion."""
    scores: dict[str, float] = {}
    records: dict[str, dict[str, Any]] = {}

    for rank, hit in enumerate(dense_hits, start=1):
        cid = str(hit["chunk_id"])
        scores[cid] = scores.get(cid, 0.0) + (1.0 / (k + rank))
        records[cid] = hit

    for rank, hit in enumerate(sparse_hits, start=1):
        cid = str(hit["chunk_id"])
        scores[cid] = scores.get(cid, 0.0) + (1.0 / (k + rank))
        if cid not in records:
            if dense_by_id and cid in dense_by_id:
                records[cid] = dense_by_id[cid]
            else:
                records[cid] = hit

    ranked = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
    return [records[cid] for cid, _ in ranked[:top_n]]
