#!/bin/sh
# Apply the reference patch to the workspace copy of searchmix.
# Works in the solve container (workspace at /workspace, patch beside
# this script) and in a full repository checkout.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PATCH_FILE="$SCRIPT_DIR/reference.patch"
if [ -n "${WORKSPACE_DIR:-}" ]; then
  TARGET="$WORKSPACE_DIR"
elif [ -d /workspace/searchmix ]; then
  TARGET=/workspace
elif [ -d "$SCRIPT_DIR/../workspace/searchmix" ]; then
  TARGET="$SCRIPT_DIR/../workspace"
else
  TARGET="$PWD/workspace"
fi
python3 - "$PATCH_FILE" "$TARGET" <<'PYEOF'
import pathlib
import sys

patch = pathlib.Path(sys.argv[1]).read_text().splitlines()
target = pathlib.Path(sys.argv[2]) / "searchmix" / "core.py"
lines = target.read_text().splitlines()
out = []
src = 0
i = 0
while i < len(patch):
    line = patch[i]
    if line.startswith("@@ "):
        header = line.split("@@")[1].strip().split()
        old_start = int(header[0].split(",")[0].lstrip("-"))
        while src < old_start - 1:
            out.append(lines[src])
            src += 1
        i += 1
        while i < len(patch) and not patch[i].startswith("@@ "):
            body = patch[i]
            if body.startswith("+") and not body.startswith("+++"):
                out.append(body[1:])
            elif body.startswith("-") and not body.startswith("---"):
                src += 1
            elif body.startswith(" "):
                out.append(lines[src])
                src += 1
            i += 1
    else:
        i += 1
out.extend(lines[src:])
target.write_text("\n".join(out) + "\n")
print("reference patch applied to", target)
PYEOF
