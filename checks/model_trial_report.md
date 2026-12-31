# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 20827 / 84 | 5.317 s | edited 0 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 20418 / 111 | 6.252 s | edited 0 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 21064 / 56 | 4.913 s | edited 0 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 19945 / 3819 | 80.188 s | edited 2 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 33.652 s | exit 1; Ran 124 tests in 3.616s / FAILED (failures=3) |

## Calibration Summary

- Total API-metered tokens consumed: `82254` input tokens, `4070` output tokens.
- Distinct files modified autonomously by the blind model: `2` (`workspace/searchmix/core.py, workspace/searchmix/text.py`).
- Complete unified diff preserved in `checks/model_trial_diff.patch` (`17864` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Ran 124 tests in 3.616s | FAILED (failures=3)`).
