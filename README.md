# search-mix-perf-lab

A Harbor task environment for cross module evolution of site search
and recommendation mixing, built around measured latency, throughput
and memory bounds on a deterministic seeded corpus. Start with
`instruction.md` for the bottleneck profile, the five module
contracts and the boundary rules.

## Layout

1. `task.yaml`, `instruction.md`, `Dockerfile`, `docker-compose.yml`
   at the root. The solve service mounts only `workspace/`, so the
   solving container never sees tests, solution patches or
   checkpoints. The verify service mounts the whole repository.
2. `workspace/searchmix/core.py` holds the baseline engine to
   evolve, `workspace/searchmix/corpus.py` the seeded synthetic
   corpus generator, and `workspace/bench.py` the latency,
   throughput and memory bench that prints one JSON line.
3. `solution/solve.sh` applies `solution/reference.patch`.
   `solution/alt_impl.patch` is a second, structurally different
   implementation that passes the same behavior tests.
4. `tests/` contains behavior only grading tests split by milestone
   plus performance bounds and an anti cheat scan.
5. `milestones/DAG.json` and `milestones/trace.jsonl` describe the
   milestone graph and its timing and token record.
   `checkpoints/m1` to `checkpoints/m4` hold per milestone input,
   expected output, performance budget and regression scope.
6. `eval_logs/` holds the verification entrypoint
   `eval_logs/run_verify.sh`, the real run logs
   `unmodified_fail.txt`, `patched_pass.txt`, `alt_impl_pass.txt`
   and `negative_suite.txt`, plus mutation, milestone, model trial,
   anti cheat and SPDX reports.
7. `LICENSE` and `LICENSING.md` carry the MIT grant, the SPDX
   dependency table and the provenance statement. `SHA256SUMS` at
   the root covers every repository file except itself.

## Verify

Run `bash eval_logs/run_verify.sh` from the repository root. It
checks that the unmodified baseline fails, that both implementations
pass, that negative controls are rejected, that mutation and
milestone replay reports hold, and that the checksum manifest
verifies. Then run `sha256sum -c SHA256SUMS` and confirm every line
reports OK. Container rerun: `docker compose build --no-cache`
followed by `docker compose run --rm verify`.
