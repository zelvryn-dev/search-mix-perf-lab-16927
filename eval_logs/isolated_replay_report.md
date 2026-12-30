# Isolated replay report

Isolated attempts were executed in clean sandbox copies
holding only workspace/ and instruction.md, offline, with
the Python standard library only. Isolation from tests,
solution patches and checkpoints was checked before each
attempt and tests were used only for scoring afterwards.
Token counts are estimates at four characters per token over
the visible input files and the resulting core module. No
container build time is claimed; the Dockerfile and compose
file are provided for containerized reruns.

1. starter_unmodified: passed=False, 110 tests, failures=49, errors=0, elapsed 0.694 s, input_tokens_est=15898, output_tokens_est=1092
1. synonym_only_spot_fix: passed=False, 110 tests, failures=48, errors=0, elapsed 0.637 s, input_tokens_est=15898, output_tokens_est=1092
1. alt_path_candidate: passed=True, 110 tests, failures=0, errors=0, elapsed 0.708 s, input_tokens_est=15898, output_tokens_est=3546

Reading: the starter and the synonym only spot fix both fail
the suite, so surface repairs do not pass. The alt path
candidate, written with a different structure from the
reference, passes, which shows the specification is solvable
from the instruction alone and is not tied to one code shape.
Losses concentrate in the cross module behaviors: normalized
cache keys, quota mixing and version guards.
