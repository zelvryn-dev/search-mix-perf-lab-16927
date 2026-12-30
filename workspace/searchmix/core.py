"""Site search serving engine.

The engine holds the document and card pools in memory, answers
queries through term matching over title, tag and body fields, and
records outcome metrics for the query log rollup. Ranking order is
score descending with document id ascending on ties, so repeated
runs over one corpus return identical lists.
"""
import time

from .config import EngineConfig
from .metrics import QueryMetrics
from .models import (FEATURE_VERSION, SCHEMA_VERSION, Document,
                     FeatureVersionError, index_by_id)
from .text import document_terms, normalize_query
from .validation import clamp_limit, validate_preferences, validate_query_text

__all__ = [
    "FEATURE_VERSION", "SCHEMA_VERSION", "Document", "FeatureVersionError",
    "SearchEngine", "normalize_query",
]


class SearchEngine:
    """In memory search over a document pool and a card pool."""

    def __init__(self, docs, recommendations=(), cache_capacity=128,
                 now_day=100):
        self.config = EngineConfig(
            cache_capacity=cache_capacity, now_day=now_day).validate()
        self.cache_capacity = cache_capacity
        self.now_day = now_day
        self._docs = index_by_id(docs)
        self._recs = index_by_id(recommendations)
        self._doc_terms = {
            doc_id: document_terms(doc)
            for doc_id, doc in self._docs.items()}
        self._metrics = QueryMetrics()
        self._updates = 0

    def document_count(self):
        return len(self._docs)

    def card_count(self):
        return len(self._recs)

    def get_document(self, doc_id):
        return self._docs.get(doc_id)

    def get_card(self, card_id):
        return self._recs.get(card_id)

    def search(self, query, limit=10, preferences=None, rec_quota=None,
               feature_version=FEATURE_VERSION):
        started = time.perf_counter()
        query = validate_query_text(query)
        limit = clamp_limit(limit, default=self.config.default_limit,
                            maximum=self.config.max_limit)
        validate_preferences(preferences)
        terms = normalize_query(query)
        if not terms:
            payload = {"status": "empty_query", "results": [],
                       "normalized_terms": [], "cache_hit": False}
            self._record(payload, started)
            return payload
        results = []
        for doc_id, doc in self._docs.items():
            haystack = self._doc_terms[doc_id]
            hits = sum(1 for term in terms if term in haystack)
            if hits:
                results.append({"id": doc.id, "score": float(hits),
                                "source": "search", "title": doc.title})
        results.sort(key=lambda e: (-e["score"], e["id"]))
        results = results[:limit]
        payload = {"status": "ok" if results else "no_recall",
                   "results": results, "normalized_terms": terms,
                   "cache_hit": False}
        self._record(payload, started)
        return payload

    def _record(self, payload, started):
        latency_ms = (time.perf_counter() - started) * 1000.0
        self._metrics.record(payload["status"], payload["results"],
                             cache_hit=payload["cache_hit"],
                             latency_ms=latency_ms)

    def update_document(self, doc):
        """Insert or replace one document or card record."""
        if doc.kind == "rec":
            self._recs[doc.id] = doc
        else:
            self._docs[doc.id] = doc
            self._doc_terms[doc.id] = document_terms(doc)
        self._updates += 1
        return 0

    def remove_document(self, doc_id, kind="doc"):
        if kind == "rec":
            removed = self._recs.pop(doc_id, None)
        else:
            removed = self._docs.pop(doc_id, None)
            self._doc_terms.pop(doc_id, None)
        if removed is not None:
            self._updates += 1
        return removed is not None

    def stats(self):
        return {"hits": 0, "misses": 0, "evictions": 0,
                "invalidations": 0, "size": 0,
                "capacity": self.cache_capacity}

    def metrics_summary(self):
        summary = self._metrics.summary()
        summary["documents"] = self.document_count()
        summary["cards"] = self.card_count()
        summary["updates"] = self._updates
        return summary
