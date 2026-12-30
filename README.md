# search-mix-perf-lab

Bottleneck profile first: on the seeded corpus (seed 16927, 800
documents, 120 recommendation cards) the serving path spends its
time in candidate scoring over the recall set, the dedup and quota
walk in the mixer, and repeated work on hot queries. Memory
pressure comes from holding postings and per document feature data
at the same time. Measured targets, cache disabled for the latency
run: single query p95 at most 35 ms over 400 seeded queries, batch
throughput at least 400 queries per second, peak traced memory at
most 256 MiB, and identical scores ordered by document id ascending
so repeat runs produce identical result lists.
`workspace/bench.py` prints these numbers as one JSON line.

This repository is a Harbor task environment for evolving site
search and recommendation mixing across four coupled milestones.
Start with `instruction.md` for the milestone contracts and the
boundary rules.

## Layout

1. `task.yaml`, `instruction.md`, `Dockerfile`,
   `requirements.lock` and `docker-compose.yml` sit at the root.
   The solve service mounts only `workspace/`, so the solving
   container never sees tests, solution patches or checkpoints.
   The verify service mounts the whole repository and runs the
   full suite with live infrastructure required. Postgres
   (`postgres:16.4-alpine`) and Redis (`redis:7.2-alpine`) run as
   backing services with healthchecks on an internal network;
   `db/init/` holds the single SQL schema and seed file mounted
   into the Postgres init directory. The api service serves real
   HTTP on port 8080 with a `/health` probe that checks Postgres
   and Redis on every request.
2. `workspace/searchmix/` is the serving package: `core.py` holds
   the engine, `text.py` tokenization, `corpus.py` the seeded
   corpus generator, `pg_store.py` the pg8000 Postgres store,
   `redis_cache.py` the redis.Redis shared cache,
   `http_service.py` the ThreadingHTTPServer shell and
   `service.py` the wiring, with sibling modules for
   configuration, models, validation, statement builders, cache
   keys, metrics, serialization, pagination, reporting, the CLI
   and the bench harness. `workspace/fixtures/` holds sample
   documents and queries. `workspace/bench.py` is the bench entry.
3. `solution/solve.sh` applies `solution/reference.patch`, or
   `solution/alt_impl.patch` with `ALT=1`. Both patches apply with
   no argument or with a target path argument, using only the
   Python standard library. The alt implementation uses a
   different architecture and passes the same behavior tests.
4. `tests/` contains behavior grading tests split by milestone,
   plus boundary, platform module, service module, performance
   bound, anti cheat and live integration tests. The live tests
   run whenever REQUIRE_LIVE_INFRA=1 or PGHOST is present and
   check Postgres rows, Redis keys and TTLs and HTTP round trips
   with native clients. `tests/test.sh` is the executable entry.
5. `milestones/DAG.json` describes the milestone graph.
   `checkpoints/m1` to `checkpoints/m4` hold per milestone input,
   expected output, performance budget, regression scope, an
   executable `check.sh` and a `verify.sh` that preserves the
   test exit code.
6. `eval_logs/` holds the verification entrypoint
   `eval_logs/run_verify.sh`, run logs for the starter, reference
   and alt variants, and the negative control, mutation, milestone
   replay, isolated replay, package scan, anti cheat and SPDX
   reports.
7. `LICENSE` and `LICENSE_AND_PROVENANCE.md` carry the MIT grant,
   the SPDX dependency table and the provenance statement.
   `SHA256SUMS` at the root covers every repository file except
   itself.

## Verify

Run `bash eval_logs/run_verify.sh` from the repository root. It
checks that the unmodified starter fails with a real gradient,
that both implementations pass, that negative controls are
rejected, that mutation and milestone replay hold, that bench
numbers sit inside the bounds above, and that the checksum
manifest verifies. Then run `sha256sum -c SHA256SUMS` and confirm
every line reports OK. Container rerun: `docker compose build
--no-cache` followed by `docker compose run --rm verify`.
