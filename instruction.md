# Search mix perf lab: five module evolution under measured bounds

## Bottleneck profile and targets, stated first

The baseline in `workspace/searchmix/core.py` does exact token
matching with equal field weights. Profiling the seeded corpus shows
the evolved pipeline spends its time in three places: candidate
scoring over the recall set, the dedup and quota walk in the mixer,
and repeated work on hot queries that a normalized cache key would
absorb. Memory pressure comes from holding the recall structure and
per document feature data at the same time.

Measured targets on the deterministic corpus from
`workspace/searchmix/corpus.py` with seed 16927, 800 documents and
120 recommendation cards, cache disabled for the latency run:

1. Single query p95 latency at most 35 ms over 400 seeded queries.
2. Batch throughput at least 400 queries per second on the same run.
3. Peak traced memory at most 256 MiB while building the engine and
   serving the query batch.
4. Identical scores order by document id ascending, always, so two
   runs over the same seed produce byte identical result lists.

`workspace/bench.py` prints these numbers as one JSON line. The
grading tests assert the same bounds with the same seed.

## What to evolve

Keep the public API shape: `Document`, `FeatureVersionError`,
`SearchEngine` and `normalize_query` in `searchmix.core`, with
`FEATURE_VERSION = 3` and `SCHEMA_VERSION = 2`. Change behavior
inside that shape across five coupled modules.

### M1 Query understanding

`normalize_query(query)` returns canonical terms, deduplicated in
first occurrence order:

1. Lowercase, split on non alphanumeric characters, drop stopwords:
   the, a, an, and, or, of, to, in, for, on, with, is, are, at, by,
   from.
2. Map synonyms and pinyin aliases to one canonical term:
   notebook and bijiben to laptop; cellphone, mobile and shouji to
   phone; sneakers and trainers to shoes; paobu to running; film
   and dianying to movie; bike and zixingche to bicycle; kafei to
   coffee; caipu to recipe; lvyou to travel; yinyue to music;
   xiangji to camera; shoubiao to watch.
3. Correct one edit typos against the known vocabulary (laptop,
   phone, shoes, running, movie, bicycle, coffee, recipe, travel,
   music, camera, watch, garden, python, data, search, health,
   finance, cooking, hiking, winter, summer, guide, review, price,
   battery, screen, keyboard, trail, marathon, kitchen, photo,
   lens, ticket, hotel, flight). One edit means one insertion,
   deletion, substitution or adjacent transposition, terms shorter
   than four characters are never corrected, and ties between
   candidate corrections resolve to the alphabetically first word.
4. Unknown terms survive unchanged. Document text is canonicalized
   with the same rules, so a document titled with a synonym matches
   the canonical query term.

### M2 Recall and feature scoring

Recall is field weighted. For each distinct normalized term a
document earns 3.0 if the term appears in the title, 2.0 if it
appears in the tags, and 1.0 if it appears in the body, summed over
terms. Only documents with a positive text score are recalled for
the search pool; a preference match alone never recalls a document.

Score for a recalled document, with `now_day` fixed at engine
construction (default 100):

    age = max(0, now_day - updated_day)
    score = text * 0.5 ** (age / 30) + 0.8 * preference + 0.05 * popularity

where preference is the sum of `preferences[tag]` over the document
tags. Output scores are rounded to six decimals. Sorting is score
descending, then document id ascending.

Feature version contract: constructing an engine with a document or
recommendation whose `feature_version` differs from 3, calling
`search(..., feature_version=X)` with X other than 3, or updating
with a stale version document must raise `FeatureVersionError`.
Silent downgrade is a failure.

### M3 Mix and dedup

Recommendation cards are scored with the same formula. A card is
eligible when its text score is positive or its preference sum is
positive. Mixing rules:

1. Default recommendation quota is `limit // 4`. An explicit
   `rec_quota` is clamped into the range 0 to limit and acts as a
   hard cap. With the default quota, if the search pool cannot fill
   its slots, extra cards fill the remaining slots up to limit. If
   cards run short, search results fill instead.
2. Dedup across pools: when the same id appears as both a search
   result and a card, only the higher scored entry survives, ties
   keep the search entry, and the freed slot is refilled from the
   same pool when more candidates exist.
3. Cards interleave through the list rather than clustering at the
   end. Order inside each source is preserved.
4. Empty recommendation input, quota zero, and limits smaller than
   the pool all behave as the rules above imply. The result list
   never exceeds limit and never repeats an id.

### M4 Cache keyed by the normalized query, with invalidation

This milestone has the back edge: the cache key is built from the
M1 normalized terms, not the raw query string. Two raw queries that
normalize to the same terms, with the same limit, preferences and
quota, must hit the same entry, so a synonym query and a typo query
share the canonical entry.

1. `search` returns `cache_hit` true on a hit with identical
   results, and `stats()` reports hits, misses, evictions,
   invalidations, size and capacity.
2. Capacity zero disables storage. Otherwise the cache is LRU:
   a hit refreshes recency, and inserting past capacity evicts the
   least recently used entry. After eviction, repeating the query
   recomputes and returns results equal to a direct computation.
3. `update_document(doc)` inserts or replaces a document or card,
   returns how many cache entries it invalidated, and must drop
   every entry whose normalized terms intersect the old or new
   document terms, plus every entry whose result list contains the
   document id. Unrelated entries stay cached. A stale feature
   version update raises and changes nothing.

### Boundary behavior

1. Empty query, whitespace, punctuation only, or stopwords only:
   status `empty_query`, empty results, empty normalized terms.
2. Terms with no recall and no eligible card: status `no_recall`,
   empty results. This outcome is cacheable like any other.
3. Otherwise status `ok`.
4. All tied scores: strict document id ascending order.
5. Duplicate query terms count once.

## Milestone dependency graph

M1 query understanding feeds M2 recall and scoring, and also feeds
M4 because the cache key is the normalized term tuple. M2 feeds M3
mixing. M3 feeds M4 because cached payloads are mixed lists.
Edges: M1 to M2, M1 to M4, M2 to M3, M3 to M4. The graph is in
`milestones/DAG.json`, and checkpoints with input, expected output,
performance budget and regression scope live in `checkpoints/m1`
through `checkpoints/m4`. Each checkpoint also carries a
`verify.sh` that runs its milestone test module and preserves the
exit code.

## Environment and rules

Python 3.12 with two pinned drivers from `requirements.lock`:
pg8000 1.31.2 for Postgres and redis 5.2.1 for Redis, installed
into the image at build time. The solve container mounts only
`workspace/`; tests, solution patches and checkpoints are not
present while solving. The compose stack runs Postgres 16.4 and
Redis 7.2 with healthchecks on an internal network, one schema
plus seed file under `db/init/`, an api service serving real HTTP
on port 8080, and a verify service that runs the full suite with
live infrastructure required. When PGHOST is present the package
connects through pg8000.dbapi and executes real SQL and
transactions; when REDIS_HOST is present it executes real Redis
commands through redis.Redis; the HTTP service is a
ThreadingHTTPServer whose search callback is late bound into the
installed core, so POST /search, POST /documents, GET /stats and
GET /health all reflect the current implementation. The health
endpoint probes Postgres with SELECT 1 and Redis with PING on
every request. A served search writes its mixed payload to Redis
once with a bounded TTL and records one query log row in
Postgres. All data is seeded and generated locally; there is no
real catalog or user data. Determinism is part of the contract:
no wall clock in result ordering, no unseeded randomness, no dict
iteration order leaks into result ordering.
