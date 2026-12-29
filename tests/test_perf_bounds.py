import os
import sys
import time
import tracemalloc
import unittest

sys.path.insert(0, os.environ.get(
    "SEARCHMIX_WORKSPACE",
    os.path.join(os.path.dirname(__file__), "..", "workspace")))

from searchmix.core import SearchEngine
from searchmix.corpus import benchmark_queries, generate_corpus


class PerfBoundsTests(unittest.TestCase):
    def test_seeded_corpus_latency_throughput_memory(self):
        docs, recs = generate_corpus(seed=16927, n_docs=800, n_recs=120)
        engine = SearchEngine(docs, recs, cache_capacity=0)
        queries = benchmark_queries(seed=16927, count=400)
        latencies = []
        started = time.perf_counter()
        for query in queries:
            tick = time.perf_counter()
            engine.search(query, limit=10)
            latencies.append((time.perf_counter() - tick) * 1000.0)
        elapsed = time.perf_counter() - started
        tracemalloc.start()
        traced_docs, traced_recs = generate_corpus(seed=16927, n_docs=800,
                                                   n_recs=120)
        traced = SearchEngine(traced_docs, traced_recs, cache_capacity=0)
        for query in queries[:50]:
            traced.search(query, limit=10)
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        latencies.sort()
        p95 = latencies[int(0.95 * len(latencies))]
        self.assertLessEqual(p95, 35.0, "p95 %.3f ms" % p95)
        self.assertGreaterEqual(len(queries) / elapsed, 400.0,
                                "throughput %.1f qps" % (len(queries) / elapsed))
        self.assertLessEqual(peak / (1024 * 1024), 256.0)

    def test_same_seed_same_results(self):
        docs_a, recs_a = generate_corpus(seed=16927, n_docs=200, n_recs=40)
        docs_b, recs_b = generate_corpus(seed=16927, n_docs=200, n_recs=40)
        engine_a = SearchEngine(docs_a, recs_a)
        engine_b = SearchEngine(docs_b, recs_b)
        for query in ("laptop battery", "notebook", "paobu shoes",
                      "movie ticket"):
            self.assertEqual(engine_a.search(query)["results"],
                             engine_b.search(query)["results"])

    def test_different_seed_changes_corpus(self):
        docs_a, _ = generate_corpus(seed=16927, n_docs=50, n_recs=0)
        docs_b, _ = generate_corpus(seed=4242, n_docs=50, n_recs=0)
        self.assertNotEqual([d.title for d in docs_a],
                            [d.title for d in docs_b])


if __name__ == "__main__":
    unittest.main()
