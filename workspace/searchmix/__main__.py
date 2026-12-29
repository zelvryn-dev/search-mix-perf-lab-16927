"""Smoke entrypoint: build the seeded corpus and run one search."""
import json
import sys

from .core import SearchEngine
from .corpus import generate_corpus

if __name__ == "__main__":
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 16927
    docs, recs = generate_corpus(seed=seed, n_docs=200, n_recs=40)
    engine = SearchEngine(docs, recs)
    result = engine.search("notebook battery", limit=5)
    print(json.dumps({"seed": seed, "status": result["status"],
                      "ids": [r["id"] for r in result["results"]]},
                     sort_keys=True))
