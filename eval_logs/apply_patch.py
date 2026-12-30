"""Unified diff applier for multi file patches.

The solve container has no git or patch binary, so verification and
solution application share this standard library implementation.
Context and deletion lines are verified against the target file, so
a patch that does not match the shipped starter fails loudly
instead of producing a half applied tree.
"""
import pathlib
import re

_HUNK_RE = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_patch(patch_text):
    sections = []
    current = None
    lines = patch_text.splitlines()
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
            match = _HUNK_RE.match(line)
            if not match:
                raise ValueError("unreadable hunk header: %s" % line)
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
        raise ValueError("patch holds no file sections")
    return sections


def apply_section(section, workspace_dir):
    rel = section["path"]
    if rel.startswith("workspace/"):
        rel = rel[len("workspace/"):]
    destination = pathlib.Path(workspace_dir) / rel
    source = destination.read_text().splitlines() \
        if destination.exists() else []
    out = []
    cursor = 0
    for old_start, body in section["hunks"]:
        start = max(old_start - 1, 0)
        if start < cursor:
            raise ValueError("overlapping hunks in %s" % rel)
        out.extend(source[cursor:start])
        cursor = start
        for entry in body:
            marker, content = entry[:1], entry[1:]
            if marker == "+":
                out.append(content)
            elif marker in ("-", " "):
                if cursor >= len(source) or source[cursor] != content:
                    raise ValueError(
                        "patch context mismatch in %s near line %d"
                        % (rel, cursor + 1))
                if marker == " ":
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


def apply_patch_text(patch_text, workspace_dir):
    return [apply_section(section, workspace_dir)
            for section in parse_patch(patch_text)]


def apply_patch_file(patch_path, workspace_dir):
    return apply_patch_text(pathlib.Path(patch_path).read_text(),
                            workspace_dir)
