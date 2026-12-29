"""Latency, throughput and memory bench on the seeded corpus.

Usage: python3 bench.py [seed] [n_docs] [n_queries]
Prints one JSON line. The cache is disabled so the numbers measure
the recall, scoring and mixing path rather than cache hits.
"""
import json
import sys
import time
import tracemalloc

from searchmix.core import SearchEngine
from searchmix.corpus import benchmark_queries, generate_corpus


def run(seed=16927, n_docs=800, n_queries=400):
    docs, recs = generate_corpus(seed=seed, n_docs=n_docs)
    engine = SearchEngine(docs, recs, cache_capacity=0)
    queries = benchmark_queries(seed=seed, count=n_queries)
    latencies = []
    started = time.perf_counter()
    for query in queries:
        tick = time.perf_counter()
        engine.search(query, limit=10)
        latencies.append((time.perf_counter() - tick) * 1000.0)
    elapsed = time.perf_counter() - started
    tracemalloc.start()
    traced_docs, traced_recs = generate_corpus(seed=seed, n_docs=n_docs)
    traced = SearchEngine(traced_docs, traced_recs, cache_capacity=0)
    for query in queries[:50]:
        traced.search(query, limit=10)
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    latencies.sort()
    p95 = latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))]
    return {
        "seed": seed,
        "docs": len(docs),
        "recs": len(recs),
        "queries": len(queries),
        "p95_ms": round(p95, 3),
        "mean_ms": round(sum(latencies) / len(latencies), 3),
        "throughput_qps": round(len(queries) / elapsed, 1),
        "peak_mib": round(peak / (1024 * 1024), 3),
    }


if __name__ == "__main__":
    args = [int(a) for a in sys.argv[1:4]]
    print(json.dumps(run(*args), sort_keys=True))
