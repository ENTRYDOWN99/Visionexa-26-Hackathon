"""Optional local LLM benchmark enforcing ``LLM_RAM_BUDGET_GB`` (Milestone 6).

No LLM model is downloaded or run by default in ``PROFILE=lite``.
Pass candidate models explicitly when evaluating ``lite_plus`` / ``standard``.

Usage (from ``backend/`` with venv activated):
    python -m scripts.benchmark_llm --backend ollama --models <model-tag> --ram-budget-gb 3
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import psutil

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.llm import LlamaCppLLMClient, LLMClient, OllamaLLMClient
from app.core.prompts import SYSTEM_RAG_JSON, build_rag_user_prompt
from app.core.rag import verify_generated_answer

_SAMPLE_CASES: list[dict[str, Any]] = [
    {
        "question": "What is the minimum passing percentage?",
        "hits": [
            {
                "chunk_id": "mu:v1:1",
                "metadata": {"filename": "syllabus.pdf", "page": 2},
                "document": "Standards of Passing: 40%. Scheme: 40% Internal and 60% External.",
            }
        ],
        "expected_fact": "40",
    },
    {
        "question": "How many credits are needed for UG Diploma?",
        "hits": [
            {
                "chunk_id": "mu:v1:2",
                "metadata": {"filename": "syllabus.pdf", "page": 3},
                "document": "Exit option: UG Diploma with 88 cumulative credits and 4 credits NSQF.",
            }
        ],
        "expected_fact": "88",
    },
]


def _make_client(backend: str, model: str) -> LLMClient:
    if backend == "ollama":
        return OllamaLLMClient(model_name=model)
    if backend == "llama_cpp":
        return LlamaCppLLMClient(model_path=model)
    raise ValueError(f"Unsupported backend: {backend!r}")


def evaluate_llm_candidate(
    client: LLMClient,
    *,
    ram_budget_gb: float,
    timeout_s: int = 60,
) -> dict[str, Any]:
    """Run sample JSON RAG prompts against one candidate LLM and check RAM budget."""
    budget_mb = ram_budget_gb * 1024.0
    baseline_mb = psutil.Process().memory_info().rss / (1024 * 1024)
    peak_mb = baseline_mb

    latencies_ms: list[float] = []
    json_valid = 0
    num_preserved = 0
    fact_ok = 0
    total_tokens_out = 0

    try:
        for case in _SAMPLE_CASES:
            prompt = build_rag_user_prompt(case["question"], case["hits"])
            t0 = time.perf_counter()
            resp = client.generate(SYSTEM_RAG_JSON, prompt, timeout_s=timeout_s)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            peak_mb = max(peak_mb, psutil.Process().memory_info().rss / (1024 * 1024))
            total_tokens_out += resp.tokens_out

            try:
                parsed = json.loads(resp.text)
                if isinstance(parsed, dict) and {"answerable", "answer", "used_chunk_ids", "needs_human"}.issubset(parsed):
                    json_valid += 1
                    hit_map = {h["chunk_id"]: h for h in case["hits"]}
                    ver = verify_generated_answer(
                        str(parsed.get("answer", "")),
                        list(parsed.get("used_chunk_ids") or []),
                        hit_map,
                    )
                    if ver.ok:
                        num_preserved += 1
                    if case["expected_fact"] in str(parsed.get("answer", "")):
                        fact_ok += 1
            except json.JSONDecodeError:
                pass
    finally:
        client.unload()

    n = len(_SAMPLE_CASES)
    total_s = max(sum(latencies_ms) / 1000.0, 1e-6)
    exceeds_budget = (peak_mb - baseline_mb) > budget_mb

    return {
        "backend": client.backend_name,
        "model": client.model_name,
        "json_validity_rate": round(json_valid / n, 4),
        "number_preservation_rate": round(num_preserved / n, 4),
        "answer_correctness_rate": round(fact_ok / n, 4),
        "p50_latency_ms": round(float(np.percentile(latencies_ms, 50)), 2),
        "p95_latency_ms": round(float(np.percentile(latencies_ms, 95)), 2),
        "tokens_per_sec": round(total_tokens_out / total_s, 2),
        "peak_rss_mb": round(peak_mb, 1),
        "ram_delta_mb": round(peak_mb - baseline_mb, 1),
        "ram_budget_mb": round(budget_mb, 1),
        "rejected_over_budget": exceeds_budget,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark optional local LLM candidates.")
    parser.add_argument("--backend", choices=["ollama", "llama_cpp"], required=True)
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--ram-budget-gb", type=float, default=3.0)
    parser.add_argument("--timeout-s", type=int, default=60)
    args = parser.parse_args()

    results = []
    for model in args.models:
        client = _make_client(args.backend, model)
        results.append(evaluate_llm_candidate(client, ram_budget_gb=args.ram_budget_gb, timeout_s=args.timeout_s))
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
