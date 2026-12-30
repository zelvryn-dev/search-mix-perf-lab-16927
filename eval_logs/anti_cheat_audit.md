# Anti cheat audit

Scope: whether grading data can be hardcoded, whether the reference
leaks into the solving workspace, and whether tests check behavior
rather than surface format. All checks below were executed in this
sandbox and the numbers are taken from the logs beside this file.

## Hardcoding resistance

1. The corpus is generated from seed 16927 by
   `workspace/searchmix/corpus.py`, and the performance tests also
   build a second corpus from a different seed and assert the
   documents differ, so a memorized answer list for one seed does
   not generalize.
2. The hardcoded sample answer negative control, which returns a
   fixed result for the most common query, was rejected by the
   suite. See `negative_suite.txt`; all six negative controls were
   rejected.
3. `tests/test_anti_cheat.py` scans the engine source for the seed
   value and answer tables, checks every workspace import against
   the standard library allowlist plus the pinned pg8000 and redis
   drivers, and scans the workspace for grading path references.

## Reference leakage

1. The Dockerfile copies only `requirements.lock`, `workspace/`,
   `db/init/` and `instruction.md` into the image and the compose
   solve service mounts only `./workspace`. Tests, solution
   patches, checkpoints, milestones and eval logs are absent while
   solving. The anti cheat test and `scan_package.py` assert these
   copy lines directly.
2. The shipped starter fails 49 of 124 tests with the four live
   integration tests skipped offline, recorded in
   `unmodified_fail.txt`, so the suite keeps a real gradient
   between shipped behavior and target behavior. Inside compose
   verify the live tests run against real Postgres, Redis and
   HTTP and fail on the starter search behavior as well.
3. The isolated replay in `isolated_replay_report.md` verified
   before each attempt that the sandbox held only `workspace/` and
   `instruction.md`. The starter and a synonym only spot fix
   failed; the alt implementation passed.

## Behavior depth

1. Tests assert exact scores from the published formula, ordering
   under ties, quota counts, dedup winners, cache hit and eviction
   order, invalidation scope, platform module behavior and
   measured latency, throughput and memory bounds. None of them
   assert on source text except the anti cheat scan itself.
2. Mutation testing killed 33 of 33 semantic mutants, so small
   behavior changes in weights, decay, quota, dedup, cache keys,
   eviction, invalidation, version guards and status reporting are
   each caught by at least one test. See `mutation_report.json`.
3. Two structurally different implementations pass the same suite.
   The reference spreads the work across the text, cache store and
   core modules with an OrderedDict LRU. The alt implementation
   lives in the core module alone, corrects typos by generating
   edit variants, keeps its cache on a hand rolled linked list and
   mixes by insertion. Patch text similarity is recorded in
   `package_scan.json`.

## Residual risks

Timing bounds can flake on a heavily loaded grader. The recorded
reference bench in `bench.json` shows p95 under 1 ms against a
35 ms bound and throughput above 1800 qps against a 400 qps bound
on this sandbox, which leaves more than an order of magnitude of
headroom on both. Peak traced memory is near 1.2 MiB against a
256 MiB cap. The alt bench in `bench_alt.json` sits in the same
range.
