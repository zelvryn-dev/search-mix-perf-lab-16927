"""Document records and feature version types for the serving path.

A document record carries the text fields that recall reads, the
tags that preference scoring reads, and the freshness and popularity
signals that ranking reads. Recommendation cards reuse the same
record shape with kind set to "rec" so both pools travel through one
scoring and serialization path.
"""
from dataclasses import dataclass, field

FEATURE_VERSION = 3
SCHEMA_VERSION = 2

KIND_DOC = "doc"
KIND_REC = "rec"
KNOWN_KINDS = (KIND_DOC, KIND_REC)


class FeatureVersionError(ValueError):
    """Raised when a record or request carries an unexpected version."""


@dataclass(frozen=True)
class Document:
    """One searchable document or recommendation card."""

    id: int
    title: str
    body: str
    tags: tuple = ()
    updated_day: int = 0
    popularity: float = 0.0
    feature_version: int = FEATURE_VERSION
    kind: str = KIND_DOC

    def is_card(self):
        return self.kind == KIND_REC

    def tag_set(self):
        return frozenset(self.tags)

    def with_tags(self, tags):
        return Document(
            id=self.id, title=self.title, body=self.body,
            tags=tuple(tags), updated_day=self.updated_day,
            popularity=self.popularity,
            feature_version=self.feature_version, kind=self.kind)

    def age_on(self, now_day):
        return max(0, now_day - self.updated_day)


@dataclass(frozen=True)
class SearchRequest:
    """Normalized view of one incoming search call."""

    query: str
    limit: int = 10
    preferences: dict = field(default_factory=dict)
    rec_quota: object = None
    feature_version: int = FEATURE_VERSION

    def preference_items(self):
        return tuple(sorted(self.preferences.items()))


@dataclass(frozen=True)
class ResultEntry:
    """One ranked row in a mixed result list."""

    id: int
    score: float
    source: str
    title: str

    def as_dict(self):
        return {"id": self.id, "score": self.score,
                "source": self.source, "title": self.title}


def check_feature_version(version, context):
    """Return version when it matches the serving feature version."""
    if version != FEATURE_VERSION:
        raise FeatureVersionError(
            "%s feature_version %r does not match serving version %d"
            % (context, version, FEATURE_VERSION))
    return version


def partition_records(records):
    """Split an iterable of records into document and card lists."""
    docs = []
    cards = []
    for record in records:
        if record.kind == KIND_REC:
            cards.append(record)
        else:
            docs.append(record)
    return docs, cards


def index_by_id(records):
    """Build an id keyed mapping, keeping the last record per id."""
    indexed = {}
    for record in records:
        indexed[record.id] = record
    return indexed
