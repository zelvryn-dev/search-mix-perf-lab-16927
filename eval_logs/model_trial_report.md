# Model trial report

Isolated scripted attempts were executed in clean sandbox
copies holding only workspace/ and instruction.md, offline,
with the Python standard library only. Isolation from tests,
solution patches and checkpoints was checked before each
attempt and tests were used only for scoring afterwards.
Token counts are estimates at four characters per token over
the visible input files and the resulting core module. No
container build time is claimed; the Dockerfile and compose
file are provided for containerized reruns.

- baseline_unmodified: passed=False, 59 tests, failures=33, errors=1, elapsed 4.456 s, input_tokens_est=3760, output_tokens_est=686
- synonym_only_spot_fix: passed=False, 59 tests, failures=32, errors=1, elapsed 4.578 s, input_tokens_est=3760, output_tokens_est=705
- alt_path_candidate: passed=True, 59 tests, failures=0, errors=0, elapsed 1.033 s, input_tokens_est=3760, output_tokens_est=2199

Reading: the baseline and the synonym only spot fix both fail
the suite, so surface repairs do not pass. The alt path
candidate, written with a different structure from the
reference, passes, which shows the specification is solvable
from the instruction alone and is not tied to one code shape.
Losses concentrate in the cross module behaviors: normalized
cache keys, quota mixing and version guards.
