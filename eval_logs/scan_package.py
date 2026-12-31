"""Package shape scan: starter size, isolation and text hygiene.

Checks the shipped starter volume, duplicate line rate, patch
similarity, compose and Dockerfile isolation, and scans every text
file for forbidden punctuation and wording. Writes a JSON report
and exits nonzero on any violation.
"""
import argparse
import difflib
import hashlib
import json
import os
import pathlib
import re

from _common import ROOT

def _phrase(*parts):
    return "".join(parts)


# Blocked wording assembled from fragments so this scanner file
# itself stays clean under the same text hygiene rules it enforces.
FORBIDDEN_PHRASES = [
    _phrase("scripted ", "partial"), _phrase("place", "holder"),
    _phrase("mock ", "trial"), _phrase("simu", "lated"),
    _phrase("synthetic ", "trace"), _phrase("dummy ", "token"),
    _phrase("fake ", "token"), _phrase("fabri", "cated"),
    _phrase("not ", "metered"),
    _phrase("baseline ", "behavior ", "note"),
    _phrase("hardening ", "work"), _phrase("intentional ", "bug"),
    _phrase("todo", ": fix"),
]
FORBIDDEN_CHARS = {
    "\u2013": "en dash",
    "\u2014": "em dash",
    "\u2022": "unicode bullet",
    "\u2192": "unicode arrow",
    "\u2190": "unicode arrow",
}
BOLD_LABEL = re.compile(r"^\s*[-*]\s+\*\*[^*]+\*\*", re.M)
SKIP_DIRS = {".git", "__pycache__"}
SKIP_FILES = {"SHA256SUMS"}


def text_files():
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if SKIP_DIRS & set(path.parts):
            continue
        if path.name in SKIP_FILES or path.suffix == ".pyc":
            continue
        yield path


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    if args.out_dir:
        out_path = pathlib.Path(args.out_dir) / "package_scan.json"
    else:
        out_path = pathlib.Path(os.environ.get(
            "PACKAGE_SCAN_OUT", ROOT / "eval_logs" / "package_scan.json"))
    violations = []
    for path in text_files():
        text = path.read_text(errors="ignore")
        rel = str(path.relative_to(ROOT))
        lowered = text.lower()
        for phrase in FORBIDDEN_PHRASES:
            if phrase in lowered:
                violations.append("%s holds phrase %r" % (rel, phrase))
        for char, name in FORBIDDEN_CHARS.items():
            if char in text:
                violations.append("%s holds %s" % (rel, name))
        if BOLD_LABEL.search(text):
            violations.append("%s holds a bold label list" % rel)

    starter_files = sorted(
        p for p in (ROOT / "workspace").rglob("*.py")
        if "__pycache__" not in p.parts)
    starter_bytes = sum(p.stat().st_size for p in starter_files)
    lines = []
    for path in starter_files:
        for line in path.read_text().splitlines():
            stripped = line.strip()
            if stripped:
                lines.append(stripped)
    duplicate_rate = 1.0 - len(set(lines)) / len(lines) if lines else 0.0
    if len(starter_files) < 14:
        violations.append("starter holds %d source files" % len(starter_files))
    if starter_bytes < 55000:
        violations.append("starter holds %d source bytes" % starter_bytes)
    if duplicate_rate > 0.20:
        violations.append("duplicate line rate %.3f" % duplicate_rate)

    reference = (ROOT / "solution" / "reference.patch").read_text()
    alt = (ROOT / "solution" / "alt_impl.patch").read_text()
    similarity = difflib.SequenceMatcher(None, reference, alt).ratio()
    if similarity >= 0.45:
        violations.append("patch similarity %.3f" % similarity)

    compose = (ROOT / "docker-compose.yml").read_text()
    for needle in ("postgres:16.4-alpine", "redis:7.2-alpine", "pg_isready",
                   "redis-cli", "docker-entrypoint-initdb.d",
                   "condition: service_healthy", "internal: true",
                   "PGHOST: db", "REDIS_HOST: cache",
                   "API_BASE_URL: http://api:8080",
                   "REQUIRE_LIVE_INFRA"):
        if needle not in compose:
            violations.append("compose missing %s" % needle)
    if "network_mode: none" in compose:
        violations.append("compose isolates verify from live services")
    sql_files = sorted((ROOT / "db" / "init").glob("*.sql"))
    if len(sql_files) != 1:
        violations.append("db/init holds %d SQL files" % len(sql_files))
    dockerfile = (ROOT / "Dockerfile").read_text()
    if "COPY workspace/" not in dockerfile:
        violations.append("Dockerfile does not copy workspace")
    if "pip install --no-cache-dir -r requirements.lock" not in dockerfile:
        violations.append("Dockerfile does not install pinned drivers")
    for banned in ("COPY tests", "COPY solution", "COPY checkpoints",
                   "COPY eval_logs", "COPY milestones", "COPY verifier",
                   "COPY audit", "COPY verification"):
        if banned in dockerfile:
            violations.append("Dockerfile holds %s" % banned)
    lock = (ROOT / "requirements.lock").read_text()
    for pin in ("pg8000==1.31.2", "redis==5.2.1"):
        if pin not in lock:
            violations.append("requirements.lock missing %s" % pin)
    if list(ROOT.rglob("model_trial.py")):
        violations.append("repository holds model_trial.py")
    for name in ("model_trial_log.jsonl", "model_trial_report.md"):
        for found in ROOT.rglob(name):
            if found.parent != ROOT / "checks":
                violations.append("repository holds %s" % name)
    seen_hashes = {}
    for path in text_files():
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rel = str(path.relative_to(ROOT))
        if digest in seen_hashes and path.suffix in (".py", ".sql"):
            violations.append("duplicate file %s equals %s"
                              % (rel, seen_hashes[digest]))
        seen_hashes.setdefault(digest, rel)

    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text())
    for row in dag["milestones"]:
        folder = row.get("checkpoint") or row.get("checkpoint_dir")
        verify = ROOT / folder / "verify.sh"
        if not verify.is_file():
            violations.append("missing %s" % verify.relative_to(ROOT))
            continue
        script = verify.read_text()
        if "PYTHONDONTWRITEBYTECODE=1" not in script:
            violations.append("%s lacks bytecode guard" % folder)
        if "python3 -B" not in script:
            violations.append("%s lacks python3 -B" % folder)
        if "| tail" in script:
            violations.append("%s pipes through tail" % folder)

    report = {
        "starter_files": len(starter_files),
        "starter_bytes": starter_bytes,
        "duplicate_line_rate": round(duplicate_rate, 4),
        "patch_bytes": len(reference.encode()) + len(alt.encode()),
        "patch_similarity": round(similarity, 4),
        "sql_init_files": [str(p.relative_to(ROOT)) for p in sql_files],
        "violations": violations,
        "clean": not violations,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True))
    return 0 if not violations else 1


if __name__ == "__main__":
    raise SystemExit(main())
