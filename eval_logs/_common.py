"""Shared helpers for evaluation runners."""
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from apply_patch import apply_patch_file  # noqa: E402


def make_workspace(tmp_dir, patch_name=None):
    workspace = pathlib.Path(tmp_dir) / "workspace"
    shutil.copytree(
        ROOT / "workspace", workspace,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if patch_name:
        apply_patch_file(ROOT / "solution" / patch_name, workspace)
    return workspace


def read_source(workspace, rel_path):
    return (pathlib.Path(workspace) / rel_path).read_text()


def write_source(workspace, rel_path, source):
    (pathlib.Path(workspace) / rel_path).write_text(source)


def core_source(workspace):
    return read_source(workspace, "searchmix/core.py")


def write_core(workspace, source):
    write_source(workspace, "searchmix/core.py", source)


def run_tests(workspace, pattern=None):
    cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
    if pattern:
        cmd += ["-p", pattern]
    env = dict(os.environ)
    for name in ("PGHOST", "REDIS_HOST", "REQUIRE_LIVE_INFRA",
                 "API_BASE_URL"):
        env.pop(name, None)
    env["SEARCHMIX_WORKSPACE"] = str(workspace)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    started = time.perf_counter()
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True,
                          text=True, timeout=300)
    elapsed = time.perf_counter() - started
    return proc.returncode, proc.stdout + proc.stderr, elapsed
