# Licensing and provenance

## Provenance

Every file in this repository was written for this task: the task
text, the baseline engine, both solution implementations, the
behavior tests, the evaluation runners and the synthetic corpus
generator. The corpus is generated locally from seed 16927 by
`workspace/searchmix/corpus.py`; it contains no real catalog, user,
click or customer data, no personal information and no credentials.
No third party code, text or data was copied into the package.

## Grant

The package is released under the MIT License in `LICENSE`. That
grant explicitly covers use for AI model training, AI model
evaluation and benchmarking, and modification, adaptation and
redistribution of the task, its code and its synthetic data, with
the copyright and permission notice retained.

## SPDX dependency table

| Component | Source | SPDX license |
| --- | --- | --- |
| Task code, tests, evaluation runners, synthetic data | Original, this repository | MIT |
| Python 3.12 interpreter and standard library | python:3.12.7-slim-bookworm base image | PSF-2.0 |
| Base image operating system packages | Debian slim base of the pinned image | Mixed permissive, unmodified |
| Third party Python packages | None, zero pip installs | Not applicable |

There are no copyleft dependencies in the build or the runtime
path. The Dockerfile copies only `workspace/` and installs nothing,
so the image builds offline once the pinned base image is present.
`eval_logs/spdx_inventory.json` records the machine checked
inventory produced by `eval_logs/scan_spdx.py`.
