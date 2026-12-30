"""Search and recommendation mixing package.

Serving entry points live in searchmix.core. Configuration, text
handling, storage statements, cache keys, metrics, serialization,
pagination, reporting and the bench harness sit in sibling modules
so each concern can change without touching the ranking path.
"""
from .core import Document, FeatureVersionError, SearchEngine, normalize_query
from .models import FEATURE_VERSION, SCHEMA_VERSION

__all__ = [
    "Document", "FeatureVersionError", "SearchEngine", "normalize_query",
    "FEATURE_VERSION", "SCHEMA_VERSION",
]
