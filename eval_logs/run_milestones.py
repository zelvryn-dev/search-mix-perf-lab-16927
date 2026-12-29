"""Replay the four milestone checkpoints against the reference.

Each checkpoint scenario runs for real in this process against a
fresh reference workspace. Timing is measured with perf_counter and
token counts are estimated as characters divided by four over the
instruction plus checkpoint text (input) and the replay record
(output), which is the stated estimation method in the trace.
"""
import datetime
import json
import os
import pathlib
import sys
import tempfile
import time

from _common import ROOT, make_workspace


def scenarios(engine_cls, doc_cls, normalize):
    def m1():
        return {"normalized_terms": normalize("The NOTEBOOK, bijiben and laptpo!")}
    def m2():
        engine = engine_cls([
            doc_cls(1, "weekly digest", "laptop inside", updated_day=100),
            doc_cls(2, "laptop digest", "weekly inside", updated_day=100)])
        result = engine.search("laptop")
        return {"first_id": result["results"][0]["id"],
                "status": result["status"]}
    def m3():
        docs = [doc_cls(i, "laptop guide", "laptop", updated_day=100,
                        popularity=float(100 - i)) for i in range(1, 9)]
        cards = [doc_cls(i, "laptop card", "laptop", updated_day=100,
                         kind="rec") for i in range(101, 105)]
        results = engine_cls(docs, cards).search("laptop", limit=8)["results"]
        return {"result_count": len(results),
                "rec_count": sum(1 for r in results if r["source"] == "rec"),
                "unique_ids": len({r["id"] for r in results}) == len(results)}
    def m4():
        engine = engine_cls([doc_cls(1, "laptop guide", "laptop",
                                     updated_day=100)])
        engine.search("notebook")
        hit = engine.search("laptop")["cache_hit"]
        dropped = engine.update_document(
            doc_cls(1, "laptop guide", "laptop keyboard", updated_day=100))
        return {"second_query_cache_hit": hit,
                "invalidated_at_least": 1 if dropped >= 1 else dropped}
    return [("M1", "m1", m1), ("M2", "m2", m2), ("M3", "m3", m3),
            ("M4", "m4", m4)]


def main():
    report_path = pathlib.Path(os.environ.get(
        "MILESTONES_REPORT", ROOT / "eval_logs" / "milestones_report.json"))
    with tempfile.TemporaryDirectory() as tmp:
        workspace = make_workspace(tmp, "reference.patch")
        sys.path.insert(0, str(workspace))
        from searchmix.core import Document, SearchEngine, normalize_query
        instruction = (ROOT / "instruction.md").read_text()
        records = []
        trace = []
        for milestone_id, folder, run in scenarios(
                SearchEngine, Document, normalize_query):
            checkpoint = json.loads(
                (ROOT / "checkpoints" / folder / "checkpoint.json").read_text())
            stamp = datetime.datetime.now(datetime.timezone.utc)
            tick = time.perf_counter()
            observed = run()
            wait_ms = round((time.perf_counter() - tick) * 1000, 3)
            passed = observed == checkpoint["expected"]
            record = {"milestone_id": milestone_id, "passed": passed,
                      "observed": observed, "expected": checkpoint["expected"],
                      "wait_ms": wait_ms}
            records.append(record)
            input_chars = len(instruction) + len(json.dumps(checkpoint))
            trace.append({
                "timestamp": stamp.isoformat().replace("+00:00", "Z"),
                "wait_ms": wait_ms,
                "input_tokens": round(input_chars / 4),
                "output_tokens": round(len(json.dumps(record)) / 4),
                "milestone_id": milestone_id})
            print(milestone_id, "passed" if passed else "FAILED", observed)
    report = {"seed": 16927, "all_passed": all(r["passed"] for r in records),
              "checkpoints": records}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    if os.environ.get("WRITE_TRACE") == "1":
        trace_path = ROOT / "milestones" / "trace.jsonl"
        trace_path.write_text(
            "\n".join(json.dumps(row, sort_keys=True) for row in trace) + "\n")
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
