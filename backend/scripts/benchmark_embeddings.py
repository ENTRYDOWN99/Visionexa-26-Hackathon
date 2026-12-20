"""Benchmark candidate embedding models on RAM, load time, throughput, and hit@5.

Default candidates per project scope:
- ``BAAI/bge-m3`` (MIT, 1024-dim, ~2.27 GB FP32 weights, no query instruction)
- ``intfloat/multilingual-e5-small`` (MIT, 384-dim, ~471 MB weights, requires
  ``"query: "`` and ``"passage: "`` prefixes per official model card)

Usage (from ``backend/`` with venv activated):
    python -m scripts.benchmark_embeddings --models BAAI/bge-m3 intfloat/multilingual-e5-small
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import psutil

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings


# Built-in smoke evaluation used only when tests/eval/golden_set.jsonl is empty.
_SMOKE_DOCS: list[dict[str, Any]] = [
    {
        "id": "p2_exam",
        "page": 2,
        "text": "Scheme of Examination: 40% Internal, 60% External Semester End Examination. Standards of Passing: 40%. Academic Level 5.00.",
    },
    {
        "id": "p3_credits",
        "page": 3,
        "text": "Credit Structure B.Sc. IT: Semester III has 22 credits, Semester IV has 22 credits. UG Diploma awarded with 88 cumulative credits.",
    },
    {
        "id": "p6_python",
        "page": 6,
        "text": "Title of Paper: Python Programming. Sem III Major Theory. 2 credits, 30 Hours Allotted, 50 Marks Allotted.",
    },
    {
        "id": "p11_os",
        "page": 11,
        "text": "Title of Paper: Operating System. Sem III Major Theory. 2 credits, 30 Hours Allotted, 30 Marks Allotted.",
    },
    {
        "id": "p38_mobile",
        "page": 38,
        "text": "Title of Paper: Mobile Programming. Sem IV Skill Enhancement Course Practical. Flutter and Dart. 2 credits, 30 hours, 50 Marks.",
    },
    {
        "id": "p43_grades",
        "page": 43,
        "text": "Letter Grades and Grade Points: 9.00-10.00 is O (Outstanding) Grade Point 10. Below 4.00 is F (Fail) Grade Point 0.",
    },
]

_SMOKE_QUERIES: list[dict[str, Any]] = [
    {"lang": "en", "query": "What is the passing percentage and internal external split?", "expected_id": "p2_exam"},
    {"lang": "en", "query": "How many credits are required for the UG Diploma?", "expected_id": "p3_credits"},
    {"lang": "hi", "query": "पास होने के लिए न्यूनतम कितने प्रतिशत अंक चाहिए?", "expected_id": "p2_exam"},
    {"lang": "mr", "query": "मोबाइल प्रोग्रामिंग कोर्समध्ये कोणते तंत्रज्ञान शिकवले जाते?", "expected_id": "p38_mobile"},
    {"lang": "hinglish", "query": "O grade ke liye kitna SGPI chahiye?", "expected_id": "p43_grades"},
    {"lang": "hinglish", "query": "Operating System paper kitne marks ka hai?", "expected_id": "p11_os"},
]

MODEL_PREFIXES: dict[str, tuple[str, str]] = {
    "BAAI/bge-m3": ("", ""),
    "intfloat/multilingual-e5-small": ("query: ", "passage: "),
}


@dataclass(frozen=True)
class ModelBenchmarkResult:
    """Measured resource and quality metrics for one embedding model."""

    model_name: str
    dimension: int
    load_time_s: float
    texts_per_sec: float
    baseline_rss_mb: float
    peak_rss_mb: float
    ram_delta_mb: float
    hit_at_5: float
    hits_by_lang: dict[str, float]


def _process_rss_mb() -> float:
    return psutil.Process().memory_info().rss / (1024 * 1024)


def _load_eval_data(golden_path: Path | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Use golden_set.jsonl if it contains doc/query items; otherwise use smoke set."""
    if golden_path is not None and golden_path.is_file():
        lines = [ln.strip() for ln in golden_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if lines:
            # Golden set format for Milestone 5 will be loaded here; for now fall back if missing docs.
            parsed = [json.loads(ln) for ln in lines]
            if all("doc_text" in row and "query" in row and "expected_id" in row for row in parsed):
                docs = [{"id": r["expected_id"], "text": r["doc_text"]} for r in parsed]
                queries = [
                    {"lang": r.get("language", "unknown"), "query": r["query"], "expected_id": r["expected_id"]}
                    for r in parsed
                ]
                return docs, queries
    return _SMOKE_DOCS, _SMOKE_QUERIES


def benchmark_model(
    model_name: str,
    *,
    docs: list[dict[str, Any]],
    queries: list[dict[str, Any]],
    batch_size: int = 8,
) -> ModelBenchmarkResult:
    """Load one SentenceTransformers model on CPU and measure RAM, speed, and hit@5."""
    from sentence_transformers import SentenceTransformer

    query_prefix, passage_prefix = MODEL_PREFIXES.get(model_name, ("", ""))

    gc.collect()
    baseline_rss = _process_rss_mb()
    peak_rss = baseline_rss

    t0 = time.perf_counter()
    model = SentenceTransformer(model_name, device="cpu")
    load_time_s = time.perf_counter() - t0
    peak_rss = max(peak_rss, _process_rss_mb())

    doc_texts = [f"{passage_prefix}{d['text']}" for d in docs]
    query_texts = [f"{query_prefix}{q['query']}" for q in queries]

    t1 = time.perf_counter()
    doc_vecs = model.encode(
        doc_texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    elapsed_encode = max(time.perf_counter() - t1, 1e-6)
    texts_per_sec = len(doc_texts) / elapsed_encode
    peak_rss = max(peak_rss, _process_rss_mb())

    query_vecs = model.encode(
        query_texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    peak_rss = max(peak_rss, _process_rss_mb())

    doc_mat = np.asarray(doc_vecs, dtype=np.float32)
    q_mat = np.asarray(query_vecs, dtype=np.float32)
    dim = int(doc_mat.shape[1])

    doc_ids = [d["id"] for d in docs]
    hits_total = 0
    per_lang_hits: dict[str, list[int]] = {}

    for idx, q in enumerate(queries):
        scores = doc_mat @ q_mat[idx]  # vectors are L2-normalized -> cosine similarity
        top5_indices = np.argsort(-scores)[:5]
        top5_ids = {doc_ids[i] for i in top5_indices}
        is_hit = 1 if q["expected_id"] in top5_ids else 0
        hits_total += is_hit
        per_lang_hits.setdefault(q["lang"], []).append(is_hit)

    hits_by_lang = {lang: sum(vals) / len(vals) for lang, vals in per_lang_hits.items()}
    hit_at_5 = hits_total / len(queries) if queries else 0.0

    del model
    gc.collect()

    return ModelBenchmarkResult(
        model_name=model_name,
        dimension=dim,
        load_time_s=load_time_s,
        texts_per_sec=texts_per_sec,
        baseline_rss_mb=baseline_rss,
        peak_rss_mb=peak_rss,
        ram_delta_mb=peak_rss - baseline_rss,
        hit_at_5=hit_at_5,
        hits_by_lang=hits_by_lang,
    )


def format_markdown_table(results: list[ModelBenchmarkResult]) -> str:
    """Format benchmark results as a readable Markdown table."""
    lines = [
        "| Model | Dim | Load (s) | Texts/s | Peak RSS (MB) | RAM Delta (MB) | hit@5 | By Language |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in results:
        lang_str = ", ".join(f"{k}:{v:.0%}" for k, v in sorted(r.hits_by_lang.items()))
        lines.append(
            f"| `{r.model_name}` | {r.dimension} | {r.load_time_s:.2f} | "
            f"{r.texts_per_sec:.2f} | {r.peak_rss_mb:.1f} | {r.ram_delta_mb:.1f} | "
            f"{r.hit_at_5:.0%} | {lang_str} |"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark candidate embedding models on CPU.")
    parser.add_argument(
        "--models",
        nargs="+",
        default=["BAAI/bge-m3", "intfloat/multilingual-e5-small"],
        help="Hugging Face model IDs to benchmark.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=get_settings().embed_batch_size,
        help="Batch size for encoding (default from EMBED_BATCH_SIZE).",
    )
    parser.add_argument(
        "--golden",
        type=Path,
        default=BACKEND_DIR / "tests" / "eval" / "golden_set.jsonl",
        help="Optional golden_set.jsonl path.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to write JSON benchmark metrics.",
    )
    args = parser.parse_args()

    docs, queries = _load_eval_data(args.golden)
    print(f"Benchmarking {len(args.models)} model(s) on {len(docs)} passages / {len(queries)} queries (batch_size={args.batch_size})...")
    results: list[ModelBenchmarkResult] = []
    for name in args.models:
        print(f"  -> Running {name} ...")
        res = benchmark_model(name, docs=docs, queries=queries, batch_size=args.batch_size)
        results.append(res)

    print("\n" + format_markdown_table(results))

    if args.json_out is not None:
        args.json_out.write_text(
            json.dumps([r.__dict__ for r in results], indent=2),
            encoding="utf-8",
        )
        print(f"\nSaved JSON report to {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
