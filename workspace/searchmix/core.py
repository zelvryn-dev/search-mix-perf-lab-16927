"""Baseline site search before the five module evolution.

Old behavior: exact lowercase token matching with equal field
weights, no synonym or typo handling, no recency decay, no
preference boost, no recommendation mixing, no result cache, and no
feature version guard. The task is to evolve this module to the
contract in instruction.md without changing the public API shape.
"""
import re
from dataclasses import dataclass

FEATURE_VERSION = 3
SCHEMA_VERSION = 2
STOPWORDS = frozenset(
    "the a an and or of to in for on with is are at by from".split()
)
_TOKEN_RE = re.compile(r"[a-z0-9]+")


class FeatureVersionError(ValueError):
    pass


@dataclass(frozen=True)
class Document:
    id: int
    title: str
    body: str
    tags: tuple = ()
    updated_day: int = 0
    popularity: float = 0.0
    feature_version: int = FEATURE_VERSION
    kind: str = "doc"


def _tokens(text):
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in STOPWORDS]


def normalize_query(query):
    terms = []
    for token in _tokens(query or ""):
        if token not in terms:
            terms.append(token)
    return terms


class SearchEngine:
    def __init__(self, docs, recommendations=(), cache_capacity=128, now_day=100):
        self.cache_capacity = cache_capacity
        self.now_day = now_day
        self._docs = {doc.id: doc for doc in docs}
        self._recs = {rec.id: rec for rec in recommendations}

    def search(self, query, limit=10, preferences=None, rec_quota=None,
               feature_version=FEATURE_VERSION):
        terms = normalize_query(query)
        if not terms:
            return {"status": "empty_query", "results": [],
                    "normalized_terms": [], "cache_hit": False}
        results = []
        for doc in self._docs.values():
            haystack = set(_tokens(doc.title)) | set(_tokens(doc.body)) \
                | set(_tokens(" ".join(doc.tags)))
            hits = sum(1 for term in terms if term in haystack)
            if hits:
                results.append({"id": doc.id, "score": float(hits),
                                "source": "search", "title": doc.title})
        results.sort(key=lambda e: (-e["score"], e["id"]))
        results = results[:limit]
        return {"status": "ok" if results else "no_recall",
                "results": results, "normalized_terms": terms,
                "cache_hit": False}

    def update_document(self, doc):
        if doc.kind == "rec":
            self._recs[doc.id] = doc
        else:
            self._docs[doc.id] = doc
        return 0

    def stats(self):
        return {"hits": 0, "misses": 0, "evictions": 0,
                "invalidations": 0, "size": 0,
                "capacity": self.cache_capacity}
