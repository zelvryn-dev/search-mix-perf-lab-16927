"""Input validation shared by serving, storage and tooling paths.

Validation runs at the boundary where records enter the system, so
the ranking path can assume ids are integers, text fields are
strings, and preference weights are finite numbers.
"""
import math

from .models import KNOWN_KINDS


def validate_document(document):
    """Check one record shape and return it unchanged when valid."""
    if not isinstance(document.id, int) or isinstance(document.id, bool):
        raise ValueError("document id must be an integer")
    if not isinstance(document.title, str) or not document.title.strip():
        raise ValueError("document title must be a non empty string")
    if not isinstance(document.body, str):
        raise ValueError("document body must be a string")
    if not isinstance(document.tags, tuple):
        raise ValueError("document tags must be a tuple")
    for tag in document.tags:
        if not isinstance(tag, str) or not tag.strip():
            raise ValueError("document tags must be non empty strings")
    if document.updated_day < 0:
        raise ValueError("updated_day must be non negative")
    if not math.isfinite(document.popularity):
        raise ValueError("popularity must be a finite number")
    if document.kind not in KNOWN_KINDS:
        raise ValueError("kind must be one of %r" % (KNOWN_KINDS,))
    return document


def validate_documents(documents):
    seen = set()
    for document in documents:
        validate_document(document)
        if document.id in seen and document.kind == "doc":
            raise ValueError("duplicate document id %d" % document.id)
        seen.add(document.id)
    return documents


def clamp_limit(limit, default=10, maximum=100):
    """Resolve a requested result limit into the served range."""
    if limit is None:
        return default
    if not isinstance(limit, int) or isinstance(limit, bool):
        raise ValueError("limit must be an integer")
    return max(0, min(limit, maximum))


def clamp_quota(rec_quota, limit):
    """Resolve an explicit card quota into the range 0 to limit."""
    if rec_quota is None:
        return None
    if not isinstance(rec_quota, int) or isinstance(rec_quota, bool):
        raise ValueError("rec_quota must be an integer")
    return max(0, min(rec_quota, limit))


def validate_preferences(preferences):
    """Return a plain dict copy of preference weights after checks."""
    if preferences is None:
        return {}
    cleaned = {}
    for tag, weight in preferences.items():
        if not isinstance(tag, str) or not tag:
            raise ValueError("preference tags must be non empty strings")
        value = float(weight)
        if not math.isfinite(value):
            raise ValueError("preference weights must be finite numbers")
        cleaned[tag] = value
    return cleaned


def validate_query_text(query):
    if query is None:
        return ""
    if not isinstance(query, str):
        raise ValueError("query must be a string")
    return query
