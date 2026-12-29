"""Semantic mutation testing against the behavior suite.

Each mutant is one targeted source change to the reference
implementation, executed for real against the milestone test module
that should detect it. A mutant counts as detected when that module fails.
"""
import json
import os
import pathlib
import tempfile
import time

from _common import ROOT, core_source, make_workspace, run_tests, write_core

MUTANTS = [
    ("title_weight_weakened", "TITLE_WEIGHT = 3.0", "TITLE_WEIGHT = 1.0", "test_m2*.py"),
    ("tag_weight_weakened", "TAG_WEIGHT = 2.0", "TAG_WEIGHT = 0.5", "test_m2*.py"),
    ("body_weight_inflated", "BODY_WEIGHT = 1.0", "BODY_WEIGHT = 2.5", "test_m2*.py"),
    ("half_life_stretched", "RECENCY_HALF_LIFE_DAYS = 30.0", "RECENCY_HALF_LIFE_DAYS = 300.0", "test_m2*.py"),
    ("preference_coef_zeroed", "PREFERENCE_COEF = 0.8", "PREFERENCE_COEF = 0.0", "test_m2*.py"),
    ("preference_sign_flipped", "PREFERENCE_COEF = 0.8", "PREFERENCE_COEF = -0.8", "test_m2*.py"),
    ("popularity_coef_zeroed", "POPULARITY_COEF = 0.05", "POPULARITY_COEF = 0.0", "test_m2*.py"),
    ("tie_break_reversed", "key=lambda e: (-e[\"score\"], e[\"id\"])", "key=lambda e: (-e[\"score\"], -e[\"id\"])", "test_m2*.py"),
    ("decay_age_sign_flipped", "age = max(0, self.now_day - doc.updated_day)", "age = max(0, doc.updated_day - self.now_day)", "test_m2*.py"),
    ("quota_divisor_halved", "DEFAULT_REC_QUOTA_DIVISOR = 4", "DEFAULT_REC_QUOTA_DIVISOR = 2", "test_m3*.py"),
    ("quota_zeroed", "quota = limit // DEFAULT_REC_QUOTA_DIVISOR", "quota = 0", "test_m3*.py"),
    ("search_slots_overfilled", "search_slots = min(len(search_pool), limit - quota)", "search_slots = min(len(search_pool), limit - quota + 1)", "test_m3*.py"),
    ("dedup_keeps_lower", "entry[\"score\"] > current[\"score\"]", "entry[\"score\"] < current[\"score\"]", "test_m3*.py"),
    ("dedup_last_wins", "if current is None or entry[\"score\"] > current[\"score\"]:", "if True:", "test_m3*.py"),
    ("cache_key_ignores_limit", "key = (tuple(terms), limit,", "key = (tuple(terms), 10,", "test_m4*.py"),
    ("cache_key_ignores_preferences", "tuple(sorted(preferences.items()))", "()", "test_m4*.py"),
    ("cache_key_raw_query", "key = (tuple(terms),", "key = ((query,),", "test_m4*.py"),
    ("cache_hit_flag_hidden", "\"cache_hit\": True}", "\"cache_hit\": False}", "test_m4*.py"),
    ("eviction_mru_instead_of_lru", "popitem(last=False)", "popitem(last=True)", "test_m4*.py"),
    ("invalidation_disabled", "if terms & touched or doc.id in result_ids:", "if False:", "test_m4*.py"),
    ("document_version_guard_off", "if doc.feature_version != FEATURE_VERSION:", "if False:", "test_m2*.py"),
    ("request_version_guard_off", "if feature_version != FEATURE_VERSION:", "if False:", "test_m2*.py"),
    ("stopwords_kept", "\"the a an and or of to in for on with is are at by from\"", "\"\"", "test_m1*.py"),
    ("synonym_notebook_dropped", "\"notebook\": \"laptop\",", "", "test_m1*.py"),
    ("pinyin_bijiben_dropped", "\"bijiben\": \"laptop\",", "", "test_m1*.py"),
    ("typo_correction_disabled", "candidates = [w for w in VOCAB if _edit_distance_one(term, w)]", "candidates = []", "test_m1*.py"),
    ("empty_status_wrong", "\"status\": \"empty_query\"", "\"status\": \"ok\"", "test_m1*.py"),
    ("no_recall_status_wrong", "status = \"ok\" if results else \"no_recall\"", "status = \"ok\"", "test_m2*.py"),
]


def main():
    report_path = pathlib.Path(os.environ.get(
        "MUTATION_REPORT", ROOT / "eval_logs" / "mutation_report.json"))
    started = time.perf_counter()
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        workspace = make_workspace(tmp, "reference.patch")
        reference = core_source(workspace)
        for name, old, new, pattern in MUTANTS:
            assert reference.count(old) == 1, (name, reference.count(old))
            write_core(workspace, reference.replace(old, new, 1))
            code, _output, elapsed = run_tests(workspace, pattern)
            results.append({"mutant": name, "tests": pattern,
                            "status": "detected" if code != 0 else "survived",
                            "elapsed_s": round(elapsed, 3)})
            print(name, results[-1]["status"], "%.2fs" % elapsed)
        write_core(workspace, reference)
    detected = sum(1 for r in results if r["status"] == "detected")
    report = {"seed": 16927, "total_mutants": len(results),
              "detected": detected,
              "detection_rate": round(detected / len(results), 4),
              "runtime_s": round(time.perf_counter() - started, 3),
              "results": results}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    print("mutants detected %d/%d rate %.3f runtime %.2fs"
          % (detected, len(results), report["detection_rate"], report["runtime_s"]))
    return 0 if report["detection_rate"] >= 0.85 else 1


if __name__ == "__main__":
    raise SystemExit(main())
