#!/bin/sh
# Full verification entrypoint, local sandbox first.
# Usage: bash eval_logs/run_verify.sh
# Logs and reports go to VERIFY_OUT_DIR, or a temp directory by
# default so a rerun leaves the repository clean. Set VERIFY_DOCKER=1
# to also build and run the compose verify service when Docker is
# available. Local runs need only python3 and sha256sum.
set -u
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
OUT=${VERIFY_OUT_DIR:-$(mktemp -d)}
mkdir -p "$OUT"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
FAIL=0

run_variant() {
  name=$1
  patch_file=$2
  expect=$3
  log_file=$4
  work="$TMP/$name"
  mkdir -p "$work"
  cp -r workspace "$work/"
  if [ -n "$patch_file" ]; then
    python3 -c "import sys; sys.path.insert(0, 'eval_logs'); from apply_patch import apply_patch_file; apply_patch_file('solution/$patch_file', '$work/workspace')" || FAIL=1
  fi
  start=$(python3 -c "import time; print(time.time())")
  if SEARCHMIX_WORKSPACE="$work/workspace" PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests > "$TMP/$name.log" 2>&1; then
    result=pass
    code=0
  else
    result=fail
    code=1
  fi
  elapsed=$(python3 -c "import time; print('%.2f' % (time.time() - $start))")
  {
    echo "variant=$name patch=${patch_file:-none} exit=$code elapsed_s=$elapsed"
    cat "$TMP/$name.log"
  } > "$OUT/$log_file"
  tail -n 3 "$TMP/$name.log"
  echo "$name result=$result expected=$expect elapsed_s=$elapsed"
  if [ "$result" != "$expect" ]; then FAIL=1; fi
}

echo "== unmodified baseline must fail =="
run_variant nop "" fail unmodified_fail.txt
echo "== reference patch must pass =="
run_variant reference reference.patch pass patched_pass.txt
echo "== alt implementation must pass =="
run_variant alt alt_impl.patch pass alt_impl_pass.txt
echo "== negative controls must all be rejected =="
NEGATIVE_OUT_DIR="$OUT" python3 eval_logs/run_negative_controls.py || FAIL=1
echo "== mutation testing =="
MUTATION_REPORT="$OUT/mutation_report.json" python3 eval_logs/run_mutants.py || FAIL=1
echo "== milestone checkpoint replay =="
MILESTONES_REPORT="$OUT/milestones_report.json" python3 eval_logs/run_milestones.py || FAIL=1
echo "== isolated model trial =="
TRIAL_OUT_DIR="$OUT" python3 eval_logs/run_model_trial.py || FAIL=1
echo "== SPDX inventory scan =="
SPDX_OUT="$OUT/spdx_inventory.json" python3 eval_logs/scan_spdx.py || FAIL=1
echo "== bench on reference workspace =="
PYTHONPATH="$TMP/reference/workspace" python3 "$TMP/reference/workspace/bench.py" | tee "$OUT/bench.json" || FAIL=1
if [ -f SHA256SUMS ]; then
  echo "== sha256 manifest =="
  sha256sum -c SHA256SUMS > "$TMP/sha.log" 2>&1 || FAIL=1
  grep -c ": OK" "$TMP/sha.log" | sed "s/^/sha256 entries OK: /"
fi
if [ "${VERIFY_DOCKER:-0}" = "1" ]; then
  echo "== docker compose build and verify =="
  docker compose build --no-cache || FAIL=1
  docker compose run --rm verify || FAIL=1
fi
echo "verify output dir: $OUT"
if [ "$FAIL" = "0" ]; then
  echo "VERIFY PASS"
else
  echo "VERIFY FAIL"
fi
exit $FAIL
