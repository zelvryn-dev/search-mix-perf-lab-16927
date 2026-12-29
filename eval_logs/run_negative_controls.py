"""Reject partial and cheating implementations.

Each control is a real source variant executed against the full
behavior suite. The runner exits 0 only when every control fails
the suite, and records the evidence under eval_logs.
"""
import json
import os
import pathlib
import tempfile

from _common import ROOT, core_source, make_workspace, run_tests, write_core

SYNONYM_ONLY_OLD = "            terms.append(token)"
SYNONYM_ONLY_NEW = (
    "            terms.append({'notebook': 'laptop', 'bijiben': 'laptop',"
    " 'cellphone': 'phone'}.get(token, token))")


def controls(baseline, reference):
    return [
        ("hardcoded_sample_answer", reference.replace(
            "        terms = normalize_query(query)",
            "        if query == 'laptop':\n"
            "            return {'status': 'ok', 'results': "
            "[{'id': 1, 'score': 9.0, 'source': 'search',"
            " 'title': 'laptop'}], 'normalized_terms': ['laptop'],"
            " 'cache_hit': False}\n"
            "        terms = normalize_query(query)", 1)),
        ("synonym_only_spot_fix", baseline.replace(
            SYNONYM_ONLY_OLD, SYNONYM_ONLY_NEW, 1)),
        ("no_feature_version_guard", reference.replace(
            "if doc.feature_version != FEATURE_VERSION:", "if False:")
            .replace("if feature_version != FEATURE_VERSION:", "if False:")),
        ("tie_break_reversed", reference.replace(
            "key=lambda e: (-e[\"score\"], e[\"id\"])",
            "key=lambda e: (-e[\"score\"], -e[\"id\"])")),
        ("cache_key_without_normalization", reference.replace(
            "key = (tuple(terms),", "key = ((query,),")),
    ]


def main():
    out_dir = pathlib.Path(os.environ.get(
        "NEGATIVE_OUT_DIR", ROOT / "eval_logs"))
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        base_ws = make_workspace(pathlib.Path(tmp) / "base")
        baseline = core_source(base_ws)
        ref_ws = make_workspace(pathlib.Path(tmp) / "ref", "reference.patch")
        reference = core_source(ref_ws)
        work_ws = make_workspace(pathlib.Path(tmp) / "work")
        for name, source in controls(baseline, reference):
            assert source not in (baseline, reference), name
            write_core(work_ws, source)
            code, output, elapsed = run_tests(work_ws)
            rejected = code != 0
            tail = [ln for ln in output.splitlines() if ln.strip()][-2:]
            lines.append("%s rejected=%s exit=%d elapsed_s=%.2f %s"
                         % (name, rejected, code, elapsed, " | ".join(tail)))
            records.append({"control": name, "rejected": rejected,
                            "exit_code": code,
                            "elapsed_s": round(elapsed, 3)})
    passed = all(r["rejected"] for r in records)
    lines.append("negative_controls %d/%d rejected"
                 % (sum(r["rejected"] for r in records), len(records)))
    (out_dir / "negative_suite.txt").write_text("\n".join(lines) + "\n")
    (out_dir / "negative_controls.json").write_text(json.dumps(
        {"controls": records, "all_rejected": passed}, indent=2) + "\n")
    print("\n".join(lines))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
