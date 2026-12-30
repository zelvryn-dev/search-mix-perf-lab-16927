"""Replay the four milestone checkpoints against the reference.

Each checkpoint directory holds an executable check script. This
runner builds a clean reference workspace, runs every script as a
subprocess against it, times the run with perf_counter, and
compares the printed outcome with checkpoints/mN/checkpoint.json.
With WRITE_TRACE=1 the measured rows land in
milestones/trace.jsonl. Token counts are estimated as characters
divided by four over the instruction plus checkpoint text (input)
and the script output (output); that estimation method is stated
here and in the milestone report.
"""
import datetime
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import time

from _common import ROOT, make_workspace


def check_dag():
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text())
    milestones = dag["milestones"]
    ids = [row["id"] for row in milestones]
    assert len(ids) == len(set(ids)), "duplicate milestone ids"
    for row in milestones:
        folder = row.get("checkpoint_dir") or row.get("checkpoint")
        assert folder, row
        path = ROOT / folder
        assert path.is_dir(), folder
        script = path / "check.sh"
        assert script.is_file(), script
        assert script.stat().st_mode & stat.S_IXUSR, script
        assert script.read_text().startswith("#!"), script
        for dependency in row["depends_on"]:
            assert dependency in ids, dependency
    # Kahn topological walk; a leftover node means a cycle.
    remaining = {row["id"]: set(row["depends_on"]) for row in milestones}
    order = []
    while remaining:
        ready = sorted(mid for mid, deps in remaining.items() if not deps)
        assert ready, "milestone graph has a cycle"
        for mid in ready:
            order.append(mid)
            del remaining[mid]
        for deps in remaining.values():
            deps.difference_update(ready)
    return milestones, order


def main():
    report_path = pathlib.Path(os.environ.get(
        "MILESTONES_REPORT",
        ROOT / "eval_logs" / "milestones_report.json"))
    milestones, order = check_dag()
    instruction = (ROOT / "instruction.md").read_text()
    records = []
    trace = []
    with tempfile.TemporaryDirectory() as tmp:
        workspace = make_workspace(tmp, "reference.patch")
        for row in milestones:
            folder = row.get("checkpoint_dir") or row.get("checkpoint")
            checkpoint = json.loads(
                (ROOT / folder / "checkpoint.json").read_text())
            script = ROOT / folder / "check.sh"
            stamp = datetime.datetime.now(datetime.timezone.utc)
            tick = time.perf_counter()
            proc = subprocess.run(
                [sys.executable, str(script), str(workspace)],
                capture_output=True, text=True, timeout=120,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            wait_ms = round((time.perf_counter() - tick) * 1000, 3)
            if wait_ms <= 0:
                wait_ms = 0.001
            observed = json.loads(proc.stdout.strip().splitlines()[-1])
            passed = proc.returncode == 0 and observed == checkpoint[
                "expected"]
            record = {"milestone_id": row["id"], "passed": passed,
                      "observed": observed,
                      "expected": checkpoint["expected"],
                      "wait_ms": wait_ms,
                      "exit_code": proc.returncode}
            records.append(record)
            input_chars = (len(instruction)
                           + len(json.dumps(checkpoint))
                           + len(script.read_text()))
            trace.append({
                "timestamp": stamp.isoformat().replace("+00:00", "Z"),
                "wait_ms": wait_ms,
                "input_tokens": round(input_chars / 4),
                "output_tokens": round(len(proc.stdout) / 4),
                "milestone_id": row["id"]})
            print(row["id"], "passed" if passed else "FAILED", observed,
                  "wait_ms=%.3f" % wait_ms)
    report = {"seed": 16927, "all_passed": all(r["passed"] for r in records),
              "topological_order": order,
              "token_estimation": "characters divided by four over "
              "instruction, checkpoint and script text for input, "
              "script output for output",
              "checkpoints": records}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    if os.environ.get("WRITE_TRACE") == "1":
        trace_path = ROOT / "milestones" / "trace.jsonl"
        trace_path.write_text(
            "\n".join(json.dumps(row, sort_keys=True) for row in trace)
            + "\n")
        print("trace written to", trace_path)
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
