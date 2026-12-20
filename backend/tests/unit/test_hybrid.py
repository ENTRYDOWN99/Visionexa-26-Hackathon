"""Unit tests for zero-dependency hybrid BM25 + RRF retrieval and query expansion."""

from __future__ import annotations

from app.core.hybrid import (
    bm25_search,
    detect_requested_semesters,
    doc_contains_semester,
    expand_academic_query,
    rrf_fuse,
)


def test_detect_requested_semesters_arabic_and_roman() -> None:
    assert detect_requested_semesters("what are the subjects in sem 4") == {4}
    assert detect_requested_semesters("SEM 1 syllabus") == {1}
    assert detect_requested_semesters("Semester III papers") == {3}
    assert detect_requested_semesters("3rd sem and 4th sem credits") == {3, 4}
    assert detect_requested_semesters("what is the CO of python?") == set()


def test_expand_academic_query_adds_roman_and_domain_terms() -> None:
    expanded = expand_academic_query("sem 4 ke papers kaunse hai?")
    assert "Semester IV" in expanded
    assert "Credit Structure" in expanded
    assert "Major" in expanded


def test_doc_contains_semester_matches_table_and_prose() -> None:
    table_chunk = "|  | IV | 8 | ... | Core Java | Software Engineering |"
    assert doc_contains_semester(table_chunk, 4) is True
    assert doc_contains_semester(table_chunk, 1) is False
    assert doc_contains_semester("Credit Structure (Sem. III & IV)", 3) is True
    assert doc_contains_semester("Credit Structure (Sem. III & IV)", 4) is True
    assert doc_contains_semester("Credit Structure (Sem. III & IV)", 2) is False


def test_bm25_and_rrf_promote_sem4_table_chunk() -> None:
    records = [
        {
            "chunk_id": "p21",
            "document": "Module 1 Software Engineering Agile concepts semester total 30 hours",
            "metadata": {"page": 21},
            "distance": 0.48,
        },
        {
            "chunk_id": "p3",
            "document": "| Level | Semester | Major |\n| 5.0 | IV | Core Java | Software Engineering | Computer Networks |",
            "metadata": {"page": 3},
            "distance": 0.55,
        },
    ]
    q = expand_academic_query("what are the subjects in sem 4")
    sparse = bm25_search(q, records, top_n=5)
    assert sparse[0]["chunk_id"] == "p3"

    fused = rrf_fuse([records[0], records[1]], [sparse[0]], top_n=2)
    assert fused[0]["chunk_id"] == "p3"
