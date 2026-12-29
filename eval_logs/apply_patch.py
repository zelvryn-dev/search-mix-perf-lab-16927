"""Minimal unified diff applier for single file patches.

The solve container has no git or patch binary, so verification and
solution application share this standard library implementation.
"""
import pathlib


def apply_patch_text(patch_text, target_path):
    patch = patch_text.splitlines()
    target = pathlib.Path(target_path)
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


def apply_patch_file(patch_path, workspace_dir):
    apply_patch_text(pathlib.Path(patch_path).read_text(),
                     pathlib.Path(workspace_dir) / "searchmix" / "core.py")
