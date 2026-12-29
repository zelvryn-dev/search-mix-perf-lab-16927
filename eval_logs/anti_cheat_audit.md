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
   fixed result for the most common query, was rejected with 26
   failures and 1 error over 59 tests. See `negative_suite.txt`.
3. `tests/test_anti_cheat.py` scans the engine source for the seed
   value, answer tables and imports of tests or solution code, and
   scans the whole workspace for network and subprocess use.

## Reference leakage

1. The Dockerfile copies only `workspace/` into the solve image and
   the compose solve service mounts only `./workspace`. Tests,
   solution patches, checkpoints and eval logs are absent while
   solving. The anti cheat test asserts these copy lines directly.
2. The baseline workspace contains no synonym table, decay formula
   or quota logic; the unmodified baseline fails 33 tests with 1
   error, recorded in `unmodified_fail.txt`.
3. The isolated trial in `model_trial_report.md` verified before
   each attempt that the sandbox held only `workspace/` and
   `instruction.md`.

## Behavior depth

1. Tests assert exact scores from the published formula, ordering
   under ties, quota counts, dedup winners, cache hit and eviction
   order, invalidation scope and measured latency, throughput and
   memory bounds. None of them assert on source text except the
   anti cheat scan itself.
2. Mutation testing detected 28 of 28 semantic mutants in 2.42 s, so
   small behavior changes in weights, decay, quota, dedup, cache
   keys, eviction, invalidation and version guards are each caught
   by at least one test. See `mutation_report.json`.
3. Two structurally different implementations pass the same suite:
   the reference uses an inverted index and heap selection, the alt
   implementation uses linear scans, sort based mixing and a dict
   plus list cache. A solution tied to one code shape is not
   required, and a shape matching shortcut is not sufficient.

## Residual risks

Timing bounds can flake on a heavily loaded grader. The measured
reference p95 is 1.27 ms against a 35 ms bound and throughput is
1523 qps against a 400 qps bound on this sandbox, which leaves
roughly an order of magnitude of headroom on both. Peak traced
memory is 0.957 MiB against a 256 MiB cap.
