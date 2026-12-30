#!/bin/sh
# Full verification entrypoint, local sandbox first.
# Usage: bash eval_logs/run_verify.sh
# Logs and reports go to VERIFY_OUT_DIR, or a temp directory by
# default so a rerun leaves the repository clean. Set
# VERIFY_DOCKER=1 to also build and run the compose verify service
# when Docker is available. Local runs need only python3 and
# sha256sum, and exit 0 only when every gate passes.
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
OUT=${VERIFY_OUT_DIR:-$(mktemp -d)}
mkdir -p "$OUT"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
FAIL=0

run_variant() {
  name=$1
  mode=$2
  expect=$3
  log_file=$4
  work="$TMP/$name"
  mkdir -p "$work"
  cp -r workspace "$work/"
  cp -r solution "$work/"
  find "$work" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true
  if [ "$mode" = "reference" ]; then
    bash "$work/solution/solve.sh" "$work" > "$TMP/$name.solve.log" 2>&1 || FAIL=1
  elif [ "$mode" = "alt" ]; then
    ALT=1 bash "$work/solution/solve.sh" "$work/workspace" \
      > "$TMP/$name.solve.log" 2>&1 || FAIL=1
  fi
  start=$(python3 -c "import time; print(time.time())")
  if env -u PGHOST -u REDIS_HOST -u REQUIRE_LIVE_INFRA -u API_BASE_URL \
      SEARCHMIX_WORKSPACE="$work/workspace" PYTHONDONTWRITEBYTECODE=1 \
      python3 -B -m unittest discover -s tests > "$TMP/$name.log" 2>&1; then
    result=pass
    code=0
  else
    result=fail
    code=1
  fi
  elapsed=$(python3 -c "import time; print('%.2f' % (time.time() - $start))")
  {
    echo "variant=$name mode=$mode exit=$code elapsed_s=$elapsed"
    cat "$TMP/$name.log"
  } > "$OUT/$log_file"
  tail -n 3 "$TMP/$name.log"
  echo "$name result=$result expected=$expect elapsed_s=$elapsed"
  if [ "$result" != "$expect" ]; then FAIL=1; fi
}

echo "== unmodified starter must fail =="
run_variant nop none fail unmodified_fail.txt
echo "== reference patch must pass =="
run_variant reference reference pass patched_pass.txt
echo "== alt implementation must pass =="
run_variant alt alt pass alt_impl_pass.txt
echo "== negative controls must all be rejected =="
NEGATIVE_OUT_DIR="$OUT" python3 eval_logs/run_negative_controls.py || FAIL=1
echo "== mutation testing =="
MUTATION_REPORT="$OUT/mutation_report.json" \
  python3 eval_logs/run_mutants.py || FAIL=1
echo "== milestone checkpoint replay =="
MILESTONES_REPORT="$OUT/milestones_report.json" \
  python3 eval_logs/run_milestones.py || FAIL=1
echo "== isolated replay =="
REPLAY_OUT_DIR="$OUT" python3 eval_logs/run_isolated_replay.py || FAIL=1
echo "== SPDX inventory scan =="
SPDX_OUT="$OUT/spdx_inventory.json" python3 eval_logs/scan_spdx.py || FAIL=1
echo "== package shape and text hygiene scan =="
PACKAGE_SCAN_OUT="$OUT/package_scan.json" \
  python3 eval_logs/scan_package.py || FAIL=1
echo "== compose YAML parse =="
python3 - <<'PYEOF' || FAIL=1
import pathlib
try:
    import yaml
except ImportError:
    print("pyyaml unavailable; compose checked by package scan")
    raise SystemExit(0)
doc = yaml.safe_load(pathlib.Path("docker-compose.yml").read_text())
services = doc["services"]
assert services["db"]["image"] == "postgres:16.4-alpine"
assert services["cache"]["image"] == "redis:7.2-alpine"
assert "healthcheck" in services["db"]
assert "healthcheck" in services["cache"]
assert "healthcheck" in services["api"]
assert services["solve"]["depends_on"]["db"]["condition"] == \
    "service_healthy"
assert services["verify"]["depends_on"]["api"]["condition"] == \
    "service_healthy"
assert services["verify"]["environment"]["REQUIRE_LIVE_INFRA"] == "1"
assert services["verify"]["environment"]["PGHOST"] == "db"
assert services["verify"]["environment"]["REDIS_HOST"] == "cache"
assert services["verify"]["environment"]["API_BASE_URL"] == \
    "http://api:8080"
assert "network_mode" not in services["verify"]
assert doc["networks"]["searchmix_net"]["internal"] is True
print("compose services:", ", ".join(sorted(services)))
PYEOF
if command -v docker >/dev/null 2>&1; then
  echo "== docker compose config =="
  docker compose config > "$OUT/compose_config.yml" 2>&1 || FAIL=1
fi
echo "== bench on reference workspace =="
if PYTHONPATH="$TMP/reference/workspace" PYTHONDONTWRITEBYTECODE=1 \
    python3 -B "$TMP/reference/workspace/bench.py" > "$OUT/bench.json" 2>&1; then
  cat "$OUT/bench.json"
else
  cat "$OUT/bench.json"
  FAIL=1
fi
echo "== bench on alt workspace =="
if PYTHONPATH="$TMP/alt/workspace" PYTHONDONTWRITEBYTECODE=1 \
    python3 -B "$TMP/alt/workspace/bench.py" > "$OUT/bench_alt.json" 2>&1; then
  cat "$OUT/bench_alt.json"
else
  cat "$OUT/bench_alt.json"
  FAIL=1
fi
python3 - "$OUT/bench.json" "$OUT/bench_alt.json" <<'PYEOF' || FAIL=1
import json
import pathlib
import sys
for name in sys.argv[1:]:
    row = json.loads(pathlib.Path(name).read_text())
    assert row["p95_ms"] <= 35.0, row
    assert row["throughput_qps"] >= 400.0, row
    assert row["peak_mib"] <= 256.0, row
    print(name, "within bounds", row)
PYEOF
if [ -f SHA256SUMS ]; then
  echo "== sha256 manifest =="
  if sha256sum -c SHA256SUMS > "$TMP/sha.log" 2>&1; then
    grep -c ": OK" "$TMP/sha.log" | sed "s/^/sha256 entries OK: /"
  else
    cat "$TMP/sha.log"
    FAIL=1
  fi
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
