"""Unit tests validating the Milestone 5 golden set schema and MAX_DISTANCE tuner."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from scripts.eval_retrieval import choose_best_max_distance, load_golden_set

GOLDEN_PATH = Path(__file__).resolve().parent.parent / "eval" / "golden_set.jsonl"


def test_golden_set_meets_language_and_oos_minimums() -> None:
    rows = load_golden_set(GOLDEN_PATH)
    assert len(rows) >= 60

    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)), "Duplicate IDs found in golden_set.jsonl"

    counts = Counter(r["language"] for r in rows)
    for lang in ("en", "hi", "mr", "hinglish", "mixed", "oos"):
        assert counts[lang] >= 10, f"Expected >=10 items for '{lang}', got {counts[lang]}"

    for row in rows:
        assert isinstance(row["query"], str) and row["query"].strip()
        assert isinstance(row["in_scope"], bool)
        if row["in_scope"]:
            assert row["expected_doc"] == "6.9-N-B.Sc.-Information-Technology-Sem.-III-IV_MAJOR.pdf"
            assert isinstance(row["expected_page"], int) and 1 <= row["expected_page"] <= 43
            assert isinstance(row["expected_key_facts"], list) and len(row["expected_key_facts"]) >= 1
        else:
            assert row["expected_doc"] is None
            assert row["expected_page"] is None


def test_choose_best_max_distance_separates_distributions() -> None:
    in_scope = [(0.12, True), (0.15, True), (0.18, True), (0.19, True)]
    oos = [0.28, 0.31, 0.35, 0.40]
    best = choose_best_max_distance(in_scope, oos)
    assert 0.19 <= best.max_distance < 0.28
    assert best.in_scope_recall == 1.0
    assert best.oos_refusal_rate == 1.0
    assert best.balanced_accuracy == 1.0
