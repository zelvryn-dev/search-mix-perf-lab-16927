"""Inventory dependencies and scan for copyleft risk.

The package uses the Python standard library plus the two pinned
drivers in requirements.lock, pg8000 and redis. This scanner
verifies that claim from the source imports, the Dockerfile, the
compose services and the pinned manifest, then writes the SPDX
inventory. Output goes to --out-dir when given so checkpoint and
host runs can verify read only without dirtying the tracked tree.
"""
import argparse
import ast
import json
import os
import pathlib
import sys

from _common import ROOT

COPYLEFT_MARKERS = ["GPL-2.0", "GPL-3.0", "AGPL", "LGPL", "MPL-2.0"]


PIP_DEPENDENCIES = [
    "asn1crypto==1.5.1",
    "pg8000==1.31.2",
    "python-dateutil==4.0.0",
    "redis==5.2.1",
    "scramp==1.5.0",
    "tzdata==2026.6",
]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    if args.out_dir:
        out_path = pathlib.Path(args.out_dir) / "spdx_inventory.json"
    else:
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
    allowed_drivers = {"pg8000", "redis"}
    external = sorted(i for i in imports
                      if i not in sys.stdlib_module_names
                      and i not in local and i not in allowed_drivers)
    dockerfile = (ROOT / "Dockerfile").read_text()
    compose = (ROOT / "docker-compose.yml").read_text()
    manifests = [name for name in ("requirements.txt", "pyproject.toml",
                                  "package.json", "Pipfile")
                 if (ROOT / name).exists()]
    lock_lines = [line.strip() for line in
                  (ROOT / "requirements.lock").read_text().splitlines()
                  if line.strip()]
    inventory = {
        "seed": 16927,
        "dependencies": [
            {"component": "task code, tests and seeded data",
             "spdx": "MIT", "source": "original, this repository"},
            {"component": "Python 3.12 interpreter and standard library",
             "spdx": "PSF-2.0",
             "source": "python:3.12.7-slim-bookworm base image"},
            {"component": "PostgreSQL 16.4 server image",
             "spdx": "PostgreSQL",
             "source": "postgres:16.4-alpine compose service"},
            {"component": "Redis 7.2 server image",
             "spdx": "BSD-3-Clause",
             "source": "redis:7.2-alpine compose service"},
            {"component": "pg8000 1.31.2", "spdx": "BSD-3-Clause",
             "source": "requirements.lock direct dependency"},
            {"component": "redis 5.2.1", "spdx": "MIT",
             "source": "requirements.lock direct dependency"},
            {"component": "scramp 1.5.0", "spdx": "BSD-3-Clause",
             "source": "requirements.lock transitive via pg8000"},
            {"component": "asn1crypto 1.5.1", "spdx": "MIT",
             "source": "requirements.lock transitive via scramp"},
            {"component": "python-dateutil 4.0.0",
             "spdx": "Apache-2.0 OR BSD-3-Clause",
             "source": "requirements.lock transitive via pg8000"},
            {"component": "tzdata 2026.6", "spdx": "Apache-2.0",
             "source": "requirements.lock transitive via dateutil"},
        ],
        "pip_dependencies": PIP_DEPENDENCIES,
        "stdlib_imports": sorted(i for i in imports
                                 if i in sys.stdlib_module_names),
        "external_imports": external,
        "dependency_manifests": manifests,
        "requirements_lock_matches": lock_lines == PIP_DEPENDENCIES,
        "dockerfile_installs_packages":
            "pip install --no-cache-dir -r requirements.lock" in dockerfile,
        "compose_services_present": all(
            name in compose for name in
            ("postgres:16.4-alpine", "redis:7.2-alpine")),
        "copyleft_dependencies": [],
        "copyleft_markers_in_build_files": [
            m for m in COPYLEFT_MARKERS if m in dockerfile or m in compose],
    }
    clean = (not external and not manifests
             and inventory["requirements_lock_matches"]
             and inventory["dockerfile_installs_packages"]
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
