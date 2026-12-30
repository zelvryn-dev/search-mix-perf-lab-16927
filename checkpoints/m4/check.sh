#!/usr/bin/env python3
"""Milestone M4 checkpoint check.

Usage: check.sh [workspace_dir]
The workspace defaults to SEARCHMIX_WORKSPACE, then the repository
workspace two levels up. Prints the observed outcome as JSON and
exits 0 only when it matches the checkpoint expectation.
"""
import json
import os
import pathlib
import sys

workspace = pathlib.Path(
    sys.argv[1] if len(sys.argv) > 1 else os.environ.get(
        "SEARCHMIX_WORKSPACE",
        pathlib.Path(__file__).resolve().parents[2] / "workspace"))
sys.path.insert(0, str(workspace))

from searchmix.core import Document, SearchEngine, normalize_query

engine = SearchEngine([
    Document(1, "laptop guide", "laptop", updated_day=100),
])
engine.search("notebook")
hit = engine.search("laptop")["cache_hit"]
dropped = engine.update_document(
    Document(1, "laptop guide", "laptop keyboard", updated_day=100))
observed = {
    "second_query_cache_hit": hit,
    "invalidated_at_least": 1 if dropped >= 1 else dropped,
}
expected = {"second_query_cache_hit": True, "invalidated_at_least": 1}

print(json.dumps(observed, sort_keys=True))
raise SystemExit(0 if observed == expected else 1)
