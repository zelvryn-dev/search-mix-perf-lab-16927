"""Latency and outcome metrics for the search serving path.

The bench harness and the serving process share these helpers so a
p95 number printed offline means the same thing as a p95 number in
the query log rollup. Percentiles use the nearest rank method over
sorted samples.
"""
import math
from collections import Counter

LATENCY_BUCKETS_MS = (1.0, 2.0, 5.0, 10.0, 20.0, 35.0, 50.0, 100.0, 250.0)


def percentile(samples, fraction):
    """Nearest rank percentile of a sample list, 0.0 when empty."""
    if not samples:
        return 0.0
    ordered = sorted(samples)
    rank = int(math.ceil(fraction * len(ordered)))
    index = max(0, min(len(ordered) - 1, rank - 1))
    return ordered[index]


def mean(samples):
    if not samples:
        return 0.0
    return sum(samples) / len(samples)


def latency_summary(samples):
    return {
        "count": len(samples),
        "mean_ms": round(mean(samples), 3),
        "p50_ms": round(percentile(samples, 0.50), 3),
        "p95_ms": round(percentile(samples, 0.95), 3),
        "p99_ms": round(percentile(samples, 0.99), 3),
        "max_ms": round(max(samples), 3) if samples else 0.0,
    }


def bucket_counts(samples, buckets=LATENCY_BUCKETS_MS):
    """Histogram counts with one overflow bucket past the last edge."""
    counts = [0] * (len(buckets) + 1)
    for sample in samples:
        for index, edge in enumerate(buckets):
            if sample <= edge:
                counts[index] += 1
                break
        else:
            counts[-1] += 1
    labels = ["le_%g" % edge for edge in buckets] + ["overflow"]
    return dict(zip(labels, counts))


class QueryMetrics:
    """Counters and latency samples recorded per served search."""

    def __init__(self):
        self._statuses = Counter()
        self._sources = Counter()
        self._latencies_ms = []
        self._result_counts = []
        self._cache_hits = 0
        self._queries = 0

    def record(self, status, results, cache_hit=False, latency_ms=None):
        self._queries += 1
        self._statuses[status] += 1
        self._result_counts.append(len(results))
        for entry in results:
            self._sources[entry.get("source", "search")] += 1
        if cache_hit:
            self._cache_hits += 1
        if latency_ms is not None:
            self._latencies_ms.append(float(latency_ms))

    def summary(self):
        return {
            "queries": self._queries,
            "statuses": dict(sorted(self._statuses.items())),
            "sources": dict(sorted(self._sources.items())),
            "cache_hits": self._cache_hits,
            "cache_hit_rate": round(
                self._cache_hits / self._queries, 4) if self._queries else 0.0,
            "mean_results": round(mean(self._result_counts), 3),
            "latency": latency_summary(self._latencies_ms),
        }

    def reset(self):
        self.__init__()


def throughput_qps(query_count, elapsed_seconds):
    if elapsed_seconds <= 0:
        return 0.0
    return query_count / elapsed_seconds


def budget_verdict(summary, p95_budget_ms, throughput_floor_qps,
                   memory_cap_mib):
    """Pass flags for one bench summary against the stated budgets."""
    return {
        "p95_within_budget": summary["p95_ms"] <= p95_budget_ms,
        "throughput_above_floor": (
            summary["throughput_qps"] >= throughput_floor_qps),
        "memory_within_cap": summary["peak_mib"] <= memory_cap_mib,
    }
