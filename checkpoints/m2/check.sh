#!/usr/bin/env python3
"""Milestone M2 checkpoint check.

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
    Document(1, "weekly digest", "laptop inside", updated_day=100),
    Document(2, "laptop digest", "weekly inside", updated_day=100),
])
result = engine.search("laptop")
observed = {
    "first_id": result["results"][0]["id"] if result["results"] else None,
    "status": result["status"],
}
expected = {"first_id": 2, "status": "ok"}

print(json.dumps(observed, sort_keys=True))
raise SystemExit(0 if observed == expected else 1)
