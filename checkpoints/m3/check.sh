#!/usr/bin/env python3
"""Milestone M3 checkpoint check.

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

docs = [Document(i, "laptop guide", "laptop", updated_day=100,
                 popularity=float(100 - i)) for i in range(1, 9)]
cards = [Document(i, "laptop card", "laptop", updated_day=100,
                  kind="rec") for i in range(101, 105)]
results = SearchEngine(docs, cards).search("laptop", limit=8)["results"]
observed = {
    "result_count": len(results),
    "rec_count": sum(1 for row in results if row["source"] == "rec"),
    "unique_ids": len({row["id"] for row in results}) == len(results),
}
expected = {"result_count": 8, "rec_count": 2, "unique_ids": True}

print(json.dumps(observed, sort_keys=True))
raise SystemExit(0 if observed == expected else 1)
