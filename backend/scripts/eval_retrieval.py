"""Offline retrieval evaluation runner and data-driven MAX_DISTANCE tuner.

Evaluates directly against the real PDF in ``backend/tests/sample_pdfs/`` (no synthetic corpus).

Usage (from ``backend/`` with venv activated):
    $env:HF_HUB_OFFLINE = "1"
    python -m scripts.eval_retrieval --model intfloat/multilingual-e5-small --json-out tests/eval/report_e5_small.json
    python -m scripts.eval_retrieval --model BAAI/bge-m3 --json-out tests/eval/report_bge_m3.json
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import psutil
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings
from app.core.embeddings import create_embedder
from app.core.ingest import ingest_pdf
from app.core.vectorstore import init_vector_store
from app.db.models import Chunk
from app.db.session import create_db_engine, init_db

MODEL_DIMS: dict[str, int] = {
    "BAAI/bge-m3": 1024,
    "intfloat/multilingual-e5-small": 384,
}


def _default_pdf_path() -> Path:
    from app.config import get_settings

    return get_settings().require_sample_pdf_path()


@dataclass(frozen=True)
class ThresholdMetrics:
    max_distance: float
    in_scope_recall: float
    in_scope_hit5_at_threshold: float
    oos_refusal_rate: float
    balanced_accuracy: float


@dataclass(frozen=True)
class EvalReport:
    pdf_filename: str
    model_name: str
    dimension: int
    total_queries: int
    in_scope_queries: int
    oos_queries: int
    ingest_chunks: int
    scanned_pages: list[int]
    flagged_chunks_count: int
    load_time_s: float
    ingest_time_s: float
    p50_latency_ms: float
    p95_latency_ms: float
    baseline_rss_mb: float
    peak_rss_mb: float
    ram_delta_mb: float
    hit_at_1: float
    hit_at_5: float
    hit_at_5_by_lang: dict[str, float]
    p3_credit_table_hit5: float
    p40_41_slip_hit5: float
    p41_has_both_q1_and_q2_q3: bool
    p3_has_markdown_table: bool
    in_scope_dist_summary: dict[str, float]
    oos_dist_summary: dict[str, float]
    distance_overlap: dict[str, Any]
    recommended_max_distance: float
    threshold_metrics: ThresholdMetrics


def _rss_mb() -> float:
    return psutil.Process().memory_info().rss / (1024 * 1024)


def _dist_summary(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    arr = np.asarray(values, dtype=np.float64)
    return {
        "min": round(float(np.min(arr)), 4),
        "p50": round(float(np.percentile(arr, 50)), 4),
        "p90": round(float(np.percentile(arr, 90)), 4),
        "max": round(float(np.max(arr)), 4),
    }


def compute_overlap_stats(in_scope_dists: list[float], oos_dists: list[float]) -> dict[str, Any]:
    if not in_scope_dists or not oos_dists:
        return {"overlaps": False}
    in_max = max(in_scope_dists)
    oos_min = min(oos_dists)
    overlaps = in_max >= oos_min
    return {
        "overlaps": overlaps,
        "oos_min": round(oos_min, 4),
        "in_scope_max": round(in_max, 4),
        "overlap_width": round(max(0.0, in_max - oos_min), 4),
        "in_scope_in_overlap_count": sum(1 for d in in_scope_dists if d >= oos_min) if overlaps else 0,
        "oos_in_overlap_count": sum(1 for d in oos_dists if d <= in_max) if overlaps else 0,
    }


def choose_best_max_distance(
    in_scope_rows: list[tuple[float, bool]],
    oos_top_dists: list[float],
) -> ThresholdMetrics:
    all_dists = [d for d, _ in in_scope_rows] + list(oos_top_dists)
    if not all_dists:
        return ThresholdMetrics(0.0, 0.0, 0.0, 0.0, 0.0)

    lo = max(0.0, min(all_dists) - 0.01)
    hi = max(all_dists) + 0.01
    candidates = np.linspace(lo, hi, num=201)

    best: ThresholdMetrics | None = None
    for thresh in candidates:
        t = float(round(thresh, 4))
        n_in = len(in_scope_rows) or 1
        n_oos = len(oos_top_dists) or 1

        answered_in = sum(1 for d, _ in in_scope_rows if d <= t)
        hit5_at_t = sum(1 for d, hit5 in in_scope_rows if d <= t and hit5)
        refused_oos = sum(1 for d in oos_top_dists if d > t)

        recall = answered_in / n_in
        hit5_rate = hit5_at_t / n_in
        refusal = refused_oos / n_oos
        balanced = 0.5 * (recall + refusal)

        metric = ThresholdMetrics(
            max_distance=t,
            in_scope_recall=round(recall, 4),
            in_scope_hit5_at_threshold=round(hit5_rate, 4),
            oos_refusal_rate=round(refusal, 4),
            balanced_accuracy=round(balanced, 4),
        )
        if best is None or (
            metric.balanced_accuracy > best.balanced_accuracy
            or (
                metric.balanced_accuracy == best.balanced_accuracy
                and metric.in_scope_hit5_at_threshold > best.in_scope_hit5_at_threshold
            )
            or (
                metric.balanced_accuracy == best.balanced_accuracy
                and metric.in_scope_hit5_at_threshold == best.in_scope_hit5_at_threshold
                and metric.max_distance < best.max_distance
            )
        ):
            best = metric

    assert best is not None
    return best


def load_golden_set(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def run_eval(model_name: str, golden_path: Path, pdf_path: Path, batch_size: int = 8) -> EvalReport:
    rows = load_golden_set(golden_path)
    dim = MODEL_DIMS.get(model_name)
    if dim is None:
        raise ValueError(f"Unknown model dimension for {model_name!r}. Known: {list(MODEL_DIMS)}")

    gc.collect()
    baseline_rss = _rss_mb()
    peak_rss = baseline_rss

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        cfg = Settings(
            _env_file=None,
            profile="lite",
            embed_model=model_name,
            embed_dim=dim,
            embed_batch_size=batch_size,
            database_url=f"sqlite:///{(tmp_path / 'eval.db').as_posix()}",
            chroma_path=str(tmp_path / "chroma"),
        )
        engine = create_db_engine(cfg.database_url)
        init_db(engine)
        store = init_vector_store(settings=cfg)
        embedder = create_embedder(cfg)

        try:
            t_load = time.perf_counter()
            embedder.embed_query("warmup")
            load_time_s = time.perf_counter() - t_load
            peak_rss = max(peak_rss, _rss_mb())

            with Session(engine) as session:
                t_ing = time.perf_counter()
                ing = ingest_pdf(
                    pdf_path=pdf_path,
                    category="general",
                    language="en",
                    session=session,
                    vectorstore=store,
                    embedder=embedder,
                    settings=cfg,
                    uploads_dir=tmp_path / "uploads",
                )
                ingest_time_s = time.perf_counter() - t_ing
                peak_rss = max(peak_rss, _rss_mb())

                p41_texts = [
                    c.text for c in session.query(Chunk).filter_by(page=41).all()
                ]
                p41_joined = "\n".join(p41_texts)
                p41_complete = ("Q1." in p41_joined and "13 marks" in p41_joined) and (
                    "Q2." in p41_joined and "Q3." in p41_joined
                )
                p3_texts = "\n".join(c.text for c in session.query(Chunk).filter_by(page=3).all())
                p3_has_md = ("|" in p3_texts and "---" in p3_texts)

                latencies_ms: list[float] = []
                in_scope_rows: list[tuple[float, bool]] = []
                in_scope_top_dists: list[float] = []
                oos_top_dists: list[float] = []
                hits_at_1 = 0
                hits_at_5 = 0
                by_lang: dict[str, list[int]] = {}
                p3_hits: list[int] = []
                p41_hits: list[int] = []

                for item in rows:
                    t_q = time.perf_counter()
                    q_vec = embedder.embed_query(item["query"])
                    hits = store.query(query_embedding=q_vec, n_results=5)
                    latencies_ms.append((time.perf_counter() - t_q) * 1000.0)
                    peak_rss = max(peak_rss, _rss_mb())

                    top_dist = hits[0]["distance"] if hits else 2.0
                    if item["in_scope"]:
                        exp_doc = item["expected_doc"]
                        exp_page = item["expected_page"]
                        matched_pages = [
                            (h["metadata"].get("filename"), h["metadata"].get("page"))
                            for h in hits
                        ]
                        is_hit1 = int(bool(matched_pages) and matched_pages[0] == (exp_doc, exp_page))
                        is_hit5 = int((exp_doc, exp_page) in matched_pages)
                        hits_at_1 += is_hit1
                        hits_at_5 += is_hit5
                        in_scope_rows.append((top_dist, bool(is_hit5)))
                        in_scope_top_dists.append(top_dist)
                        by_lang.setdefault(item["language"], []).append(is_hit5)
                        if exp_page == 3:
                            p3_hits.append(is_hit5)
                        if exp_page in (40, 41):
                            p41_hits.append(is_hit5)
                    else:
                        oos_top_dists.append(top_dist)
        finally:
            store.close()
            engine.dispose()

    n_in = len(in_scope_rows)
    n_oos = len(oos_top_dists)
    lat_arr = np.asarray(latencies_ms, dtype=np.float64)
    hit_by_lang = {lang: round(sum(v) / len(v), 4) for lang, v in sorted(by_lang.items())}
    best_thresh = choose_best_max_distance(in_scope_rows, oos_top_dists)

    return EvalReport(
        pdf_filename=pdf_path.name,
        model_name=model_name,
        dimension=dim,
        total_queries=len(rows),
        in_scope_queries=n_in,
        oos_queries=n_oos,
        ingest_chunks=ing.chunk_count,
        scanned_pages=ing.scanned_pages,
        flagged_chunks_count=len(ing.flagged_chunk_ids),
        load_time_s=round(load_time_s, 2),
        ingest_time_s=round(ingest_time_s, 2),
        p50_latency_ms=round(float(np.percentile(lat_arr, 50)), 2),
        p95_latency_ms=round(float(np.percentile(lat_arr, 95)), 2),
        baseline_rss_mb=round(baseline_rss, 1),
        peak_rss_mb=round(peak_rss, 1),
        ram_delta_mb=round(peak_rss - baseline_rss, 1),
        hit_at_1=round(hits_at_1 / n_in, 4) if n_in else 0.0,
        hit_at_5=round(hits_at_5 / n_in, 4) if n_in else 0.0,
        hit_at_5_by_lang=hit_by_lang,
        p3_credit_table_hit5=round(sum(p3_hits) / len(p3_hits), 4) if p3_hits else 0.0,
        p40_41_slip_hit5=round(sum(p41_hits) / len(p41_hits), 4) if p41_hits else 0.0,
        p41_has_both_q1_and_q2_q3=p41_complete,
        p3_has_markdown_table=p3_has_md,
        in_scope_dist_summary=_dist_summary(in_scope_top_dists),
        oos_dist_summary=_dist_summary(oos_top_dists),
        distance_overlap=compute_overlap_stats(in_scope_top_dists, oos_top_dists),
        recommended_max_distance=best_thresh.max_distance,
        threshold_metrics=best_thresh,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run real-PDF offline golden-set evaluation.")
    parser.add_argument("--model", required=True)
    parser.add_argument("--pdf", type=Path, default=None, help="Override SAMPLE_PDF_PATH from config.")
    parser.add_argument("--golden", type=Path, default=BACKEND_DIR / "tests" / "eval" / "golden_set.jsonl")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    try:
        pdf_path = args.pdf if args.pdf is not None else _default_pdf_path()
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if not pdf_path.is_file():
        print(f"ERROR: Sample PDF not found at {pdf_path}. Check SAMPLE_PDF_PATH.", file=sys.stderr)
        return 1

    report = run_eval(args.model, args.golden, pdf_path, batch_size=args.batch_size)
    print(json.dumps(asdict(report), indent=2, ensure_ascii=False))
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
