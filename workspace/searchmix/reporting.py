"""Human readable reports for corpus, engine and bench state.

Reports render as plain text lines so they read the same in a
terminal, a container log and a saved file. Numbers come from the
metrics and corpus helpers, never from a second counting path.
"""
from collections import Counter

from .text import document_terms


def corpus_report(documents, cards):
    """Counts and term coverage for one loaded corpus."""
    topic_counts = Counter()
    for document in documents:
        if document.tags:
            topic_counts[document.tags[0]] += 1
    vocabulary = set()
    for document in documents:
        vocabulary.update(document_terms(document))
    card_vocabulary = set()
    for card in cards:
        card_vocabulary.update(document_terms(card))
    return {
        "documents": len(documents),
        "cards": len(cards),
        "document_terms": len(vocabulary),
        "card_terms": len(card_vocabulary),
        "shared_terms": len(vocabulary & card_vocabulary),
        "topics": dict(sorted(topic_counts.items())),
        "newest_day": max((d.updated_day for d in documents), default=0),
        "oldest_day": min((d.updated_day for d in documents), default=0),
    }


def format_corpus_report(report):
    lines = [
        "documents %d cards %d" % (report["documents"], report["cards"]),
        "document terms %d card terms %d shared terms %d"
        % (report["document_terms"], report["card_terms"],
           report["shared_terms"]),
        "updated_day range %d to %d"
        % (report["oldest_day"], report["newest_day"]),
    ]
    for topic, count in report["topics"].items():
        lines.append("topic %s documents %d" % (topic, count))
    return "\n".join(lines) + "\n"


def format_search_result(payload):
    lines = [
        "status %s terms %s cache_hit %s"
        % (payload["status"], " ".join(payload["normalized_terms"]) or "-",
           payload["cache_hit"]),
    ]
    for rank, entry in enumerate(payload["results"], start=1):
        lines.append("%d. id=%d source=%s score=%.6f title=%s"
                     % (rank, entry["id"], entry["source"],
                        entry["score"], entry["title"]))
    return "\n".join(lines) + "\n"


def format_bench_summary(summary, verdict=None):
    lines = [
        "seed %d docs %d recs %d queries %d"
        % (summary["seed"], summary["docs"], summary["recs"],
           summary["queries"]),
        "p95_ms %.3f mean_ms %.3f throughput_qps %.1f peak_mib %.3f"
        % (summary["p95_ms"], summary["mean_ms"],
           summary["throughput_qps"], summary["peak_mib"]),
    ]
    if verdict:
        for name in sorted(verdict):
            lines.append("%s %s" % (name, "pass" if verdict[name] else "fail"))
    return "\n".join(lines) + "\n"


def health_report(engine_config, service_config, document_count,
                  card_count, cache_stats):
    """Startup health view covering config, corpus and cache state."""
    return {
        "status": "ok",
        "documents": document_count,
        "cards": card_count,
        "cache_capacity": engine_config.cache_capacity,
        "cache_size": cache_stats.get("size", 0),
        "now_day": engine_config.now_day,
        "cache_ttl_seconds": service_config.cache_ttl_seconds,
        "statement_timeout_ms": service_config.statement_timeout_ms,
    }
