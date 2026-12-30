"""Inventory dependencies and scan for copyleft risk.

The package uses the Python standard library only. This scanner
verifies that claim from the source imports, the Dockerfile, the
compose services and the absence of dependency manifests, then
writes the SPDX inventory.
"""
import ast
import json
import os
import pathlib
import sys

from _common import ROOT

COPYLEFT_MARKERS = ["GPL-2.0", "GPL-3.0", "AGPL", "LGPL", "MPL-2.0"]


def main():
    out_path = pathlib.Path(os.environ.get(
        "SPDX_OUT", ROOT / "eval_logs" / "spdx_inventory.json"))
    imports = set()
    for base in ("workspace", "tests", "eval_logs", "solution",
                 "checkpoints"):
        for path in (ROOT / base).rglob("*.py"):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.update(a.name.split(".")[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    if node.level == 0:
                        imports.add(node.module.split(".")[0])
    local = {"searchmix", "bench", "_common", "apply_patch"}
    external = sorted(i for i in imports
                      if i not in sys.stdlib_module_names and i not in local)
    dockerfile = (ROOT / "Dockerfile").read_text()
    compose = (ROOT / "docker-compose.yml").read_text()
    manifests = [name for name in ("requirements.txt", "pyproject.toml",
                                  "package.json", "Pipfile")
                 if (ROOT / name).exists()]
    inventory = {
        "seed": 16927,
        "dependencies": [
            {"component": "task code, tests and seeded data",
             "spdx": "MIT", "source": "original, this repository"},
            {"component": "Python 3.12 interpreter and standard library",
             "spdx": "PSF-2.0",
             "source": "python:3.12.7-slim-bookworm base image"},
            {"component": "PostgreSQL 16 server image",
             "spdx": "PostgreSQL",
             "source": "postgres:16-alpine compose service"},
            {"component": "Redis 7.2 server image",
             "spdx": "BSD-3-Clause",
             "source": "redis:7.2-alpine compose service"},
        ],
        "stdlib_imports": sorted(i for i in imports
                                 if i in sys.stdlib_module_names),
        "external_imports": external,
        "dependency_manifests": manifests,
        "dockerfile_installs_packages": "pip install" in dockerfile
        or "apt-get" in dockerfile,
        "compose_services_present": all(
            name in compose for name in
            ("postgres:16-alpine", "redis:7.2-alpine")),
        "copyleft_dependencies": [],
        "copyleft_markers_in_build_files": [
            m for m in COPYLEFT_MARKERS if m in dockerfile or m in compose],
    }
    clean = (not external and not manifests
             and not inventory["dockerfile_installs_packages"]
             and inventory["compose_services_present"]
             and not inventory["copyleft_markers_in_build_files"])
    inventory["clean"] = clean
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(inventory, indent=2) + "\n")
    print(json.dumps({"clean": clean, "external_imports": external,
                      "stdlib_imports": len(inventory["stdlib_imports"])},
                     sort_keys=True))
    return 0 if clean else 1


if __name__ == "__main__":
    raise SystemExit(main())
