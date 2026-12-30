#!/bin/sh
# Run the full behavior suite against a workspace copy.
# Usage: bash tests/test.sh [workspace_dir]
# Defaults to the repository workspace. SEARCHMIX_WORKSPACE, when
# set, takes precedence over the default but not over an argument.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
if [ $# -ge 1 ] && [ -n "$1" ]; then
  SEARCHMIX_WORKSPACE=$1
elif [ -z "${SEARCHMIX_WORKSPACE:-}" ]; then
  SEARCHMIX_WORKSPACE="$ROOT/workspace"
fi
export SEARCHMIX_WORKSPACE
export PYTHONDONTWRITEBYTECODE=1
cd "$ROOT"
exec python3 -m unittest discover -s tests
