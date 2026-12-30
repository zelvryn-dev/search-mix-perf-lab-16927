"""Semantic mutation testing against the behavior suite.

Each mutant is one targeted source change to the reference
implementation, executed for real against the test module that
should detect it. A mutant counts as killed when that module
fails. The reference tree is restored after every mutant.
"""
import json
import os
import pathlib
import tempfile
import time

from _common import ROOT, make_workspace, read_source, run_tests, write_source

CORE = "searchmix/core.py"
TEXT = "searchmix/text.py"
CACHE = "searchmix/cache_store.py"

MUTANTS = [
    ("title_weight_weakened", CORE, "TITLE_WEIGHT = 3.0",
     "TITLE_WEIGHT = 1.0", "test_m2*.py"),
    ("tag_weight_weakened", CORE, "TAG_WEIGHT = 2.0",
     "TAG_WEIGHT = 0.5", "test_m2*.py"),
    ("body_weight_inflated", CORE, "BODY_WEIGHT = 1.0",
     "BODY_WEIGHT = 2.5", "test_m2*.py"),
    ("half_life_stretched", CORE, "RECENCY_HALF_LIFE_DAYS = 30.0",
     "RECENCY_HALF_LIFE_DAYS = 300.0", "test_m2*.py"),
    ("preference_coef_zeroed", CORE, "PREFERENCE_COEF = 0.8",
     "PREFERENCE_COEF = 0.0", "test_m2*.py"),
    ("preference_sign_flipped", CORE, "PREFERENCE_COEF = 0.8",
     "PREFERENCE_COEF = -0.8", "test_m2*.py"),
    ("popularity_coef_zeroed", CORE, "POPULARITY_COEF = 0.05",
     "POPULARITY_COEF = 0.0", "test_m2*.py"),
    ("tie_break_reversed", CORE,
     "key=lambda e: (-e[\"score\"], e[\"id\"])",
     "key=lambda e: (-e[\"score\"], -e[\"id\"])", "test_m2*.py"),
    ("decay_age_sign_flipped", CORE,
     "age = max(0, self.now_day - doc.updated_day)",
     "age = max(0, doc.updated_day - self.now_day)", "test_m2*.py"),
    ("score_rounding_coarsened", CORE, "round(total, 6)",
     "round(total, 2)", "test_boundaries*.py"),
    ("quota_divisor_halved", CORE, "DEFAULT_REC_QUOTA_DIVISOR = 4",
     "DEFAULT_REC_QUOTA_DIVISOR = 2", "test_m3*.py"),
    ("default_quota_zeroed", CORE,
     "quota = limit // DEFAULT_REC_QUOTA_DIVISOR",
     "quota = 0", "test_m3*.py"),
    ("explicit_quota_uncapped", CORE,
     "card_count = min(rec_quota, card_len, limit)",
     "card_count = min(card_len, limit)", "test_m3*.py"),
    ("adaptive_fill_removed", CORE,
     "card_count = min(card_len, limit - search_count)",
     "card_count = card_count", "test_m3*.py"),
    ("dedup_keeps_lower", CORE,
     "if current is None or entry[\"score\"] > current[\"score\"]:",
     "if current is None or entry[\"score\"] < current[\"score\"]:",
     "test_m3*.py"),
    ("dedup_last_wins", CORE,
     "if current is None or entry[\"score\"] > current[\"score\"]:",
     "if True:", "test_m3*.py"),
    ("cards_clustered_at_end", CORE,
     "slot = int((index + 0.5) * total / len(card_entries))",
     "slot = total - len(card_entries) + index", "test_m3*.py"),
    ("preference_card_recall_off", CORE,
     "if preference_recalls and preferences:",
     "if False and preferences:", "test_m3*.py"),
    ("cache_key_ignores_limit", CORE, "key = (tuple(terms), limit,",
     "key = (tuple(terms), 10,", "test_m4*.py"),
    ("cache_key_ignores_preferences", CORE,
     "tuple(sorted(preferences.items()))", "()", "test_m4*.py"),
    ("cache_key_raw_query", CORE, "key = (tuple(terms),",
     "key = ((query,),", "test_m4*.py"),
    ("cache_hit_flag_hidden", CORE, "\"cache_hit\": True}",
     "\"cache_hit\": False}", "test_m4*.py"),
    ("eviction_mru_instead_of_lru", CACHE, "popitem(last=False)",
     "popitem(last=True)", "test_m4*.py"),
    ("lru_refresh_removed", CACHE,
     "        self._entries.move_to_end(key)\n        self.hits += 1",
     "        self.hits += 1", "test_m4*.py"),
    ("invalidation_disabled", CORE,
     "dropped = self._cache.invalidate(\n"
     "            lambda key, entry: bool(entry[\"terms\"] & touched)",
     "dropped = self._cache.invalidate(\n"
     "            lambda key, entry: False and bool(entry[\"terms\"] & touched)",
     "test_m4*.py"),
    ("request_version_guard_off", CORE,
     "check_feature_version(feature_version, \"request\")",
     "feature_version", "test_m2*.py"),
    ("update_version_guard_off", CORE,
     "check_feature_version(doc.feature_version, \"document\")\n"
     "        if doc.kind == \"rec\":",
     "doc.feature_version\n        if doc.kind == \"rec\":",
     "test_m4*.py"),
    ("stopwords_kept", TEXT,
     "\"the a an and or of to in for on with is are at by from\"",
     "\"\"", "test_m1*.py"),
    ("synonym_notebook_dropped", TEXT, "\"notebook\": \"laptop\",",
     "", "test_m1*.py"),
    ("pinyin_bijiben_dropped", TEXT, "\"bijiben\": \"laptop\",",
     "", "test_m1*.py"),
    ("typo_correction_disabled", TEXT,
     "candidates = [word for word in VOCAB if _one_edit_apart(token, word)]",
     "candidates = []", "test_m1*.py"),
    ("empty_status_wrong", CORE, "\"status\": \"empty_query\"",
     "\"status\": \"ok\"", "test_m1*.py"),
    ("no_recall_status_wrong", CORE,
     "status = \"ok\" if (search_pool or card_pool) else \"no_recall\"",
     "status = \"ok\"", "test_m2*.py"),
]


def main():
    report_path = pathlib.Path(os.environ.get(
        "MUTATION_REPORT", ROOT / "eval_logs" / "mutation_report.json"))
    started = time.perf_counter()
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        workspace = make_workspace(tmp, "reference.patch")
        originals = {}
        for _name, rel_path, _old, _new, _pattern in MUTANTS:
            if rel_path not in originals:
                originals[rel_path] = read_source(workspace, rel_path)
        for name, rel_path, old, new, pattern in MUTANTS:
            reference = originals[rel_path]
            assert reference.count(old) == 1, (name, reference.count(old))
            write_source(workspace, rel_path, reference.replace(old, new, 1))
            code, _output, elapsed = run_tests(workspace, pattern)
            write_source(workspace, rel_path, reference)
            results.append({"mutant": name, "file": rel_path,
                            "tests": pattern,
                            "status": "killed" if code != 0 else "survived",
                            "elapsed_s": round(elapsed, 3)})
            print(name, results[-1]["status"], "%.2fs" % elapsed)
    killed = sum(1 for r in results if r["status"] == "killed")
    report = {"seed": 16927, "total_mutants": len(results),
              "killed": killed,
              "kill_rate": round(killed / len(results), 4),
              "runtime_s": round(time.perf_counter() - started, 3),
              "results": results}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    print("mutants killed %d/%d rate %.3f runtime %.2fs"
          % (killed, len(results), report["kill_rate"], report["runtime_s"]))
    return 0 if report["kill_rate"] >= 0.90 else 1


if __name__ == "__main__":
    raise SystemExit(main())
