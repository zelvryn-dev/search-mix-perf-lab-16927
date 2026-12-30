"""Latency, throughput and memory bench on the seeded corpus.

Usage: python3 bench.py [seed] [n_docs] [n_queries]
Prints one JSON line. The cache is disabled so the numbers measure
the recall, scoring and mixing path rather than cache hits. Budget
targets for the default shape: p95 at most 35 ms, throughput at
least 400 queries per second, peak traced memory at most 256 MiB.
"""
import json
import sys

from searchmix.bench_harness import run_bench
from searchmix.config import BenchConfig
from searchmix.core import SearchEngine


def run(seed=16927, n_docs=800, n_queries=400):
    config = BenchConfig(seed=seed, n_docs=n_docs, n_queries=n_queries)
    return run_bench(SearchEngine, config)


if __name__ == "__main__":
    args = [int(a) for a in sys.argv[1:4]]
    print(json.dumps(run(*args), sort_keys=True))
