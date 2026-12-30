"""Seeded corpus generation for bench runs and local development.

Every document, recommendation card and bench query derives from one
integer seed through the standard library random module, so two runs
with the same seed produce identical corpora on any machine. The
topic table keeps title, tag and body vocabulary overlapping the way
a small catalog would, which is what makes recall and mixing numbers
meaningful at bench scale.
"""
import random
from collections import Counter

from .models import Document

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
CARD_ID_OFFSET = 100000


def _pick(rng, values):
    return values[rng.randrange(len(values))]


def generate_documents(rng, n_docs, start_id=1):
    docs = []
    for doc_id in range(start_id, start_id + n_docs):
        topic, words = TOPICS[rng.randrange(len(TOPICS))]
        extra = [words[rng.randrange(len(words))] for _ in range(3)]
        title = "%s %s %s" % (topic, extra[0], _pick(rng, FILLER))
        body = " ".join([topic] + extra + [_pick(rng, FILLER)
                                           for _ in range(6)])
        docs.append(Document(
            id=doc_id, title=title, body=body,
            tags=(topic, extra[1]), updated_day=rng.randrange(0, 101),
            popularity=round(rng.random() * 10, 3)))
    return docs


def generate_cards(rng, n_recs, id_offset=CARD_ID_OFFSET):
    recs = []
    for offset in range(n_recs):
        topic, words = TOPICS[rng.randrange(len(TOPICS))]
        recs.append(Document(
            id=id_offset + offset, title="%s pick %s" % (topic, words[0]),
            body="%s %s curated card" % (topic, words[1]),
            tags=(topic, words[2]), updated_day=rng.randrange(0, 101),
            popularity=round(rng.random() * 10, 3), kind="rec"))
    return recs


def generate_corpus(seed=16927, n_docs=800, n_recs=120):
    """Documents and cards for one seed, in deterministic order."""
    rng = random.Random(seed)
    docs = generate_documents(rng, n_docs)
    recs = generate_cards(rng, n_recs)
    return docs, recs


def benchmark_queries(seed=16927, count=400):
    """Two term topic queries drawn from the same seeded stream."""
    rng = random.Random(seed + 7)
    queries = []
    for _ in range(count):
        topic, words = TOPICS[rng.randrange(len(TOPICS))]
        queries.append("%s %s" % (topic, words[rng.randrange(len(words))]))
    return queries


def topic_queries(topic, count=4):
    """Fixed probe queries for one topic, used by smoke checks."""
    for name, words in TOPICS:
        if name == topic:
            return ["%s %s" % (topic, word) for word in words[:count]]
    raise ValueError("unknown topic %r" % (topic,))


def corpus_topic_counts(documents):
    counts = Counter(doc.tags[0] for doc in documents if doc.tags)
    return dict(sorted(counts.items()))


def popularity_summary(records):
    if not records:
        return {"count": 0, "min": 0.0, "max": 0.0, "mean": 0.0}
    values = [record.popularity for record in records]
    return {
        "count": len(values),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "mean": round(sum(values) / len(values), 3),
    }
