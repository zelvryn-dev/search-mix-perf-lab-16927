"""Deterministic synthetic corpus generator.

Every document, recommendation card and benchmark query is derived
from one integer seed with the standard library random module. No
real catalog, user or click data is involved at any point.
"""
import random

from .core import Document

TOPICS = [
    ("laptop", ["battery", "screen", "keyboard", "price"]),
    ("phone", ["battery", "screen", "camera", "price"]),
    ("running", ["shoes", "trail", "marathon", "guide"]),
    ("movie", ["review", "ticket", "winter", "guide"]),
    ("bicycle", ["trail", "price", "guide", "summer"]),
    ("coffee", ["kitchen", "recipe", "guide", "price"]),
    ("travel", ["hotel", "flight", "ticket", "guide"]),
    ("camera", ["lens", "photo", "review", "price"]),
    ("garden", ["summer", "winter", "guide", "kitchen"]),
    ("python", ["data", "search", "guide", "review"]),
]
FILLER = ["daily", "notes", "field", "roundup", "digest", "primer", "ledger"]


def generate_corpus(seed=16927, n_docs=800, n_recs=120):
    rng = random.Random(seed)
    docs = []
    for doc_id in range(1, n_docs + 1):
        topic, words = TOPICS[rng.randrange(len(TOPICS))]
        extra = [words[rng.randrange(len(words))] for _ in range(3)]
        title = "%s %s %s" % (topic, extra[0], FILLER[rng.randrange(len(FILLER))])
        body = " ".join([topic] + extra + [FILLER[rng.randrange(len(FILLER))]
                                           for _ in range(6)])
        docs.append(Document(
            id=doc_id, title=title, body=body,
            tags=(topic, extra[1]), updated_day=rng.randrange(0, 101),
            popularity=round(rng.random() * 10, 3)))
    recs = []
    for offset in range(n_recs):
        topic, words = TOPICS[rng.randrange(len(TOPICS))]
        recs.append(Document(
            id=100000 + offset, title="%s pick %s" % (topic, words[0]),
            body="%s %s curated card" % (topic, words[1]),
            tags=(topic, words[2]), updated_day=rng.randrange(0, 101),
            popularity=round(rng.random() * 10, 3), kind="rec"))
    return docs, recs


def benchmark_queries(seed=16927, count=400):
    rng = random.Random(seed + 7)
    queries = []
    for _ in range(count):
        topic, words = TOPICS[rng.randrange(len(TOPICS))]
        queries.append("%s %s" % (topic, words[rng.randrange(len(words))]))
    return queries
