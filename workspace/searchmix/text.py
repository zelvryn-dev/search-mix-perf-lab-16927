"""Tokenization and query term handling for recall.

Queries and document fields pass through the same tokenizer so a
term produced at index time compares equal to the same term produced
at query time. Terms are lowercase alphanumeric runs with stopwords
removed, deduplicated in first occurrence order for queries.
"""
import re
from collections import Counter

STOPWORDS = frozenset(
    "the a an and or of to in for on with is are at by from".split()
)
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def raw_tokens(text):
    """Lowercase alphanumeric tokens, stopwords included."""
    if not text:
        return []
    return _TOKEN_RE.findall(text.lower())


def tokens(text):
    """Content tokens with stopwords removed, order preserved."""
    return [token for token in raw_tokens(text) if token not in STOPWORDS]


def term_set(text):
    """Distinct content terms of one text field."""
    return frozenset(tokens(text))


def normalize_query(query):
    """Canonical query terms, deduplicated in first occurrence order."""
    terms = []
    seen = set()
    for token in tokens(query or ""):
        if token not in seen:
            seen.add(token)
            terms.append(token)
    return terms


def document_terms(document):
    """All distinct content terms across title, tags and body."""
    terms = set(tokens(document.title))
    terms.update(tokens(document.body))
    for tag in document.tags:
        terms.update(tokens(tag))
    return frozenset(terms)


def field_term_sets(document):
    """Per field term sets used by field aware recall scoring."""
    return {
        "title": term_set(document.title),
        "tags": frozenset(
            token for tag in document.tags for token in tokens(tag)),
        "body": term_set(document.body),
    }


def term_frequencies(text):
    """Content term counts for one text field."""
    return Counter(tokens(text))


def query_term_stats(query):
    """Shape summary of one raw query string for logging."""
    raw = raw_tokens(query or "")
    content = [token for token in raw if token not in STOPWORDS]
    return {
        "raw_tokens": len(raw),
        "content_tokens": len(content),
        "stopwords_dropped": len(raw) - len(content),
        "distinct_terms": len(set(content)),
    }


def join_terms(terms):
    """Stable space joined rendering of a term sequence."""
    return " ".join(terms)
