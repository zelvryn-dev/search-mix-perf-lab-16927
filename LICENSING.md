# Licensing and provenance

## Provenance

Every file in this repository was written for this task: the task
text, the serving package, both solution implementations, the
behavior tests, the evaluation runners, the SQL schema and seed
rows, and the seeded corpus generator. The corpus is generated
locally from seed 16927 by `workspace/searchmix/corpus.py`; it
contains no real catalog, user, click or customer data and no
personal information. No third party code, text or data was copied
into the package. The compose passwords are local development
values for the internal network only.

## Grant

The package is released under the MIT License in `LICENSE`. That
grant explicitly covers use for AI model training, AI model
evaluation and benchmarking, and modification, adaptation and
redistribution of the task, its code and its seeded data, with the
copyright and permission notice retained.

## SPDX dependency table

| Component | Source | SPDX license |
| --- | --- | --- |
| Task code, tests, evaluation runners, seeded data | Original, this repository | MIT |
| Python 3.12 interpreter and standard library | python:3.12.7-slim-bookworm base image | PSF-2.0 |
| Base image operating system packages | Debian slim base of the pinned image | Mixed permissive, unmodified |
| PostgreSQL 16 server | postgres:16-alpine compose service | PostgreSQL |
| Redis 7.2 server | redis:7.2-alpine compose service | BSD-3-Clause |
| Third party Python packages | None, zero pip installs | Not applicable |

There are no copyleft dependencies in the build or the runtime
path. The Dockerfile copies only `workspace/` and `instruction.md`
and installs nothing, so the image builds offline once the pinned
base image is present. `eval_logs/spdx_inventory.json` records the
machine checked inventory produced by `eval_logs/scan_spdx.py`.
