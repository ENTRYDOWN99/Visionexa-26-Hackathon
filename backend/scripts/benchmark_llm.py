"""Optional local LLM benchmark enforcing ``LLM_RAM_BUDGET_GB``.

Reads real chunks from ``SAMPLE_PDF_PATH`` and questions from ``tests/eval/canary.jsonl``
(no synthetic corpus). Fails clearly if ``SAMPLE_PDF_PATH`` is missing.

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

from app.config import get_settings
from app.core.ingest import _split_pages_into_chunks
from app.core.llm import LlamaCppLLMClient, LLMClient, OllamaLLMClient
from app.core.prompts import SYSTEM_RAG_JSON, build_rag_user_prompt
from app.core.rag import verify_generated_answer


def _load_cases_from_sample_pdf(pdf_path: Path, canary_path: Path) -> list[dict[str, Any]]:
    """Build LLM evaluation cases solely from real chunks in ``SAMPLE_PDF_PATH``."""
    if not pdf_path.is_file():
        raise FileNotFoundError(
            f"Configured SAMPLE_PDF_PATH not found: {pdf_path}. "
            "Place the test PDF at that path or update SAMPLE_PDF_PATH in .env."
        )
    if not canary_path.is_file():
        raise FileNotFoundError(f"Canary set not found: {canary_path}.")

    chunks, _ = _split_pages_into_chunks(
        pdf_path.read_bytes(),
        doc_id="llm_bench",
        version=1,
        filename=pdf_path.name,
    )
    by_page: dict[int, list[dict[str, Any]]] = {}
    for c in chunks:
        by_page.setdefault(c.page, []).append(
            {
                "chunk_id": c.chunk_id,
                "metadata": {"filename": pdf_path.name, "page": c.page},
                "document": c.text,
            }
        )

    cases: list[dict[str, Any]] = []
    for line in canary_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        page = row.get("expected_page")
        facts = row.get("expected_key_facts") or []
        if page in by_page and facts:
            cases.append(
                {
                    "id": row.get("id"),
                    "question": row["query"],
                    "hits": by_page[page][:2],
                    "expected_fact": str(facts[0]),
                }
            )
    if not cases:
        raise ValueError("No valid benchmark cases could be constructed from SAMPLE_PDF_PATH.")
    return cases


def _make_client(backend: str, model: str) -> LLMClient:
    if backend == "ollama":
        return OllamaLLMClient(model_name=model)
    if backend == "llama_cpp":
        return LlamaCppLLMClient(model_path=model)
    raise ValueError(f"Unsupported backend: {backend!r}")


def evaluate_llm_candidate(
    client: LLMClient,
    *,
    cases: list[dict[str, Any]],
    ram_budget_gb: float,
    timeout_s: int = 60,
) -> dict[str, Any]:
    """Run JSON RAG prompts derived from SAMPLE_PDF_PATH against one candidate LLM."""
    budget_mb = ram_budget_gb * 1024.0
    baseline_mb = psutil.Process().memory_info().rss / (1024 * 1024)
    peak_mb = baseline_mb

    latencies_ms: list[float] = []
    json_valid = 0
    num_preserved = 0
    fact_ok = 0
    total_tokens_out = 0

    try:
        for case in cases:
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
                    if case["expected_fact"].lower() in str(parsed.get("answer", "")).lower():
                        fact_ok += 1
            except json.JSONDecodeError:
                pass
    finally:
        client.unload()

    n = len(cases)
    total_s = max(sum(latencies_ms) / 1000.0, 1e-6)
    exceeds_budget = (peak_mb - baseline_mb) > budget_mb

    return {
        "backend": client.backend_name,
        "model": client.model_name,
        "cases": n,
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
    cfg = get_settings()
    parser = argparse.ArgumentParser(description="Benchmark optional local LLM candidates on SAMPLE_PDF_PATH.")
    parser.add_argument("--backend", choices=["ollama", "llama_cpp"], required=True)
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--pdf", type=Path, default=None, help="Override SAMPLE_PDF_PATH from config.")
    parser.add_argument("--canary", type=Path, default=BACKEND_DIR / "tests" / "eval" / "canary.jsonl")
    parser.add_argument("--ram-budget-gb", type=float, default=3.0)
    parser.add_argument("--timeout-s", type=int, default=60)
    args = parser.parse_args()

    try:
        pdf_path = args.pdf if args.pdf is not None else cfg.require_sample_pdf_path()
        cases = _load_cases_from_sample_pdf(pdf_path, args.canary)
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    results = [
        evaluate_llm_candidate(
            _make_client(args.backend, model),
            cases=cases,
            ram_budget_gb=args.ram_budget_gb,
            timeout_s=args.timeout_s,
        )
        for model in args.models
    ]
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
