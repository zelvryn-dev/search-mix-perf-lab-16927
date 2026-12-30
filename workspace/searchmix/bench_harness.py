"""Latency, throughput and memory measurement over the seeded corpus.

The latency run disables the result cache so the numbers cover the
recall, scoring and mixing path. Memory is traced over a second
engine build plus a short query batch, which captures the recall
structures and per document feature data held at the same time.
"""
import time
import tracemalloc

from .config import BenchConfig
from .corpus import benchmark_queries, generate_corpus
from .metrics import budget_verdict, latency_summary, throughput_qps


def run_bench(engine_factory, config=None):
    """Measure one engine class against the seeded bench corpus."""
    config = (config or BenchConfig()).validate()
    docs, recs = generate_corpus(seed=config.seed, n_docs=config.n_docs,
                                 n_recs=config.n_recs)
    engine = engine_factory(docs, recs, cache_capacity=0)
    queries = benchmark_queries(seed=config.seed, count=config.n_queries)
    latencies = []
    started = time.perf_counter()
    for query in queries:
        tick = time.perf_counter()
        engine.search(query, limit=10)
        latencies.append((time.perf_counter() - tick) * 1000.0)
    elapsed = time.perf_counter() - started
    peak_mib = measure_peak_memory(engine_factory, config, queries[:50])
    summary = latency_summary(latencies)
    return {
        "seed": config.seed,
        "docs": len(docs),
        "recs": len(recs),
        "queries": len(queries),
        "p95_ms": summary["p95_ms"],
        "mean_ms": summary["mean_ms"],
        "throughput_qps": round(throughput_qps(len(queries), elapsed), 1),
        "peak_mib": round(peak_mib, 3),
    }


def measure_peak_memory(engine_factory, config, queries):
    """Peak traced MiB while building an engine and serving queries."""
    tracemalloc.start()
    try:
        docs, recs = generate_corpus(seed=config.seed,
                                     n_docs=config.n_docs,
                                     n_recs=config.n_recs)
        engine = engine_factory(docs, recs, cache_capacity=0)
        for query in queries:
            engine.search(query, limit=10)
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return peak / (1024 * 1024)


def bench_with_verdict(engine_factory, config=None):
    config = (config or BenchConfig()).validate()
    summary = run_bench(engine_factory, config)
    verdict = budget_verdict(
        summary, config.p95_budget_ms, config.throughput_floor_qps,
        config.memory_cap_mib)
    return summary, verdict
