#!/bin/sh
# Apply a solution patch to a workspace copy of searchmix.
# Usage: bash solution/solve.sh [target]
#        ALT=1 bash solution/solve.sh [target]
# The target may be a repository root holding workspace/, or a
# workspace directory holding searchmix/ directly. With no target,
# the workspace beside this script wins, then /workspace, then the
# current directory. Pure python3 standard library; no git or patch
# binary is involved.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "${ALT:-0}" = "1" ]; then
  PATCH_FILE="$SCRIPT_DIR/alt_impl.patch"
else
  PATCH_FILE="$SCRIPT_DIR/reference.patch"
fi
if [ $# -ge 1 ] && [ -n "$1" ]; then
  TARGET=$1
elif [ -n "${WORKSPACE_DIR:-}" ]; then
  TARGET=$WORKSPACE_DIR
elif [ -d "$SCRIPT_DIR/../workspace/searchmix" ]; then
  TARGET="$SCRIPT_DIR/../workspace"
elif [ -d /workspace/searchmix ]; then
  TARGET=/workspace
elif [ -d "$PWD/workspace/searchmix" ]; then
  TARGET="$PWD/workspace"
else
  TARGET=$PWD
fi
python3 - "$PATCH_FILE" "$TARGET" <<'PYEOF'
import pathlib
import re
import sys

patch_path = pathlib.Path(sys.argv[1])
target = pathlib.Path(sys.argv[2])
if (target / "searchmix").is_dir():
    workspace = target
elif (target / "workspace" / "searchmix").is_dir():
    workspace = target / "workspace"
else:
    raise SystemExit("no searchmix workspace under %s" % target)


def parse_patch(text):
    sections = []
    current = None
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("+++ "):
            path = line[4:].strip()
            if path.startswith("b/"):
                path = path[2:]
            current = {"path": path, "hunks": []}
            sections.append(current)
            i += 1
        elif line.startswith("@@ ") and current is not None:
            match = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@",
                             line)
            if not match:
                raise SystemExit("unreadable hunk header: %s" % line)
            old_start = int(match.group(1))
            old_count = int(match.group(2) or "1")
            body = []
            i += 1
            consumed = 0
            while i < len(lines) and consumed < old_count:
                entry = lines[i]
                if entry.startswith("\\"):
                    i += 1
                    continue
                body.append(entry)
                if not entry.startswith("+"):
                    consumed += 1
                i += 1
            while i < len(lines) and lines[i].startswith("+") \
                    and not lines[i].startswith("+++"):
                body.append(lines[i])
                i += 1
            current["hunks"].append((old_start, body))
        else:
            i += 1
    if not sections:
        raise SystemExit("patch holds no file sections")
    return sections


def apply_section(section):
    rel = section["path"]
    if rel.startswith("workspace/"):
        rel = rel[len("workspace/"):]
    destination = workspace / rel
    source = destination.read_text().splitlines() \
        if destination.exists() else []
    out = []
    cursor = 0
    for old_start, body in section["hunks"]:
        start = max(old_start - 1, 0)
        if start < cursor:
            raise SystemExit("overlapping hunks in %s" % rel)
        out.extend(source[cursor:start])
        cursor = start
        for entry in body:
            marker, content = entry[:1], entry[1:]
            if marker == "+":
                out.append(content)
            elif marker == "-":
                if cursor >= len(source) or source[cursor] != content:
                    raise SystemExit(
                        "patch context mismatch in %s near line %d"
                        % (rel, cursor + 1))
                cursor += 1
            elif marker == " ":
                if cursor >= len(source) or source[cursor] != content:
                    raise SystemExit(
                        "patch context mismatch in %s near line %d"
                        % (rel, cursor + 1))
                out.append(source[cursor])
                cursor += 1
            elif entry == "":
                if cursor < len(source) and source[cursor] == "":
                    out.append("")
                    cursor += 1
    out.extend(source[cursor:])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(out) + "\n")
    return destination


for section in parse_patch(patch_path.read_text()):
    print("patched", apply_section(section))
PYEOF
