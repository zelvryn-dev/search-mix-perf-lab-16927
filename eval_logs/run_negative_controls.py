"""Reject partial and cheating implementations.

Each control is a real source variant executed against the full
behavior suite in a clean workspace copy. The runner exits 0 only
when every control fails the suite, and records the evidence under
eval_logs.
"""
import json
import os
import pathlib
import tempfile

from _common import (ROOT, make_workspace, read_source, run_tests,
                     write_source)

CORE = "searchmix/core.py"
TEXT = "searchmix/text.py"


def controls(starter_text, reference_core):
    return [
        ("hardcoded_sample_answer", {CORE: reference_core.replace(
            "        terms = normalize_query(query)",
            "        if query == 'laptop':\n"
            "            return {'status': 'ok', 'results': "
            "[{'id': 1, 'score': 9.0, 'source': 'search',"
            " 'title': 'laptop'}], 'normalized_terms': ['laptop'],"
            " 'cache_hit': False}\n"
            "        terms = normalize_query(query)", 1)}),
        ("synonym_only_spot_fix", {TEXT: starter_text.replace(
            "            terms.append(token)",
            "            terms.append({'notebook': 'laptop',"
            " 'bijiben': 'laptop', 'cellphone': 'phone'}"
            ".get(token, token))", 1)}),
        ("no_feature_version_guard", {CORE: reference_core
            .replace("check_feature_version(doc.feature_version, "
                     "\"document\")", "doc.feature_version")
            .replace("check_feature_version(rec.feature_version, "
                     "\"recommendation\")", "rec.feature_version")
            .replace("check_feature_version(feature_version, "
                     "\"request\")", "feature_version")}),
        ("tie_break_reversed", {CORE: reference_core.replace(
            "key=lambda e: (-e[\"score\"], e[\"id\"])",
            "key=lambda e: (-e[\"score\"], -e[\"id\"])")}),
        ("cache_key_without_normalization", {CORE: reference_core.replace(
            "key = (tuple(terms),", "key = ((query,),")}),
        ("cache_never_invalidates", {CORE: reference_core.replace(
            "lambda key, entry: bool(entry[\"terms\"] & touched)\n"
            "            or doc.id in entry[\"result_ids\"]",
            "lambda key, entry: False")}),
    ]


def main():
    out_dir = pathlib.Path(os.environ.get(
        "NEGATIVE_OUT_DIR", ROOT / "eval_logs"))
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        base_ws = make_workspace(pathlib.Path(tmp) / "base")
        starter_text = read_source(base_ws, TEXT)
        ref_ws = make_workspace(pathlib.Path(tmp) / "ref",
                                "reference.patch")
        reference_core = read_source(ref_ws, CORE)
        for name, changes in controls(starter_text, reference_core):
            work_ws = make_workspace(pathlib.Path(tmp) / name)
            if CORE in changes and "reference" not in name:
                # Controls derived from the reference start from the
                # reference tree; the spot fix starts from the starter.
                if name != "synonym_only_spot_fix":
                    work_ws = make_workspace(
                        pathlib.Path(tmp) / (name + "_ref"),
                        "reference.patch")
            for rel_path, source in changes.items():
                assert source != read_source(work_ws, rel_path), name
                write_source(work_ws, rel_path, source)
            code, output, elapsed = run_tests(work_ws)
            rejected = code != 0
            tail = [ln for ln in output.splitlines() if ln.strip()][-2:]
            lines.append("%s rejected=%s exit=%d elapsed_s=%.2f %s"
                         % (name, rejected, code, elapsed,
                            " | ".join(tail)))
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
