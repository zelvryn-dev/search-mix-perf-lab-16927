import os
import sys
import unittest

sys.path.insert(0, os.environ.get(
    "SEARCHMIX_WORKSPACE",
    os.path.join(os.path.dirname(__file__), "..", "workspace")))

from searchmix.core import Document, SearchEngine, normalize_query


def doc(doc_id, title, body="", tags=(), updated_day=100, popularity=0.0,
        **kw):
    return Document(doc_id, title, body, tags=tags,
                    updated_day=updated_day, popularity=popularity, **kw)


def pool(count, start=1):
    return [doc(i, "laptop guide", "laptop", popularity=float(100 - i))
            for i in range(start, start + count)]


def cards(count, start=101):
    return [doc(i, "laptop card", "laptop",
                popularity=float(100 - (i - 100)), kind="rec")
            for i in range(start, start + count)]


class QueryBoundaryTests(unittest.TestCase):
    def test_every_synonym_and_alias_maps(self):
        expected = {
            "notebook": "laptop", "bijiben": "laptop",
            "cellphone": "phone", "mobile": "phone", "shouji": "phone",
            "sneakers": "shoes", "trainers": "shoes", "paobu": "running",
            "film": "movie", "dianying": "movie", "bike": "bicycle",
            "zixingche": "bicycle", "kafei": "coffee", "caipu": "recipe",
            "lvyou": "travel", "yinyue": "music", "xiangji": "camera",
            "shoubiao": "watch",
        }
        for alias, canonical in expected.items():
            self.assertEqual(normalize_query(alias), [canonical], alias)

    def test_insertion_and_four_letter_correction(self):
        self.assertEqual(normalize_query("hostel"), ["hotel"])
        self.assertEqual(normalize_query("lenz"), ["lens"])
        self.assertEqual(normalize_query("keybord"), ["keyboard"])

    def test_exact_vocabulary_word_unchanged(self):
        for word in ("laptop", "marathon", "keyboard", "flight"):
            self.assertEqual(normalize_query(word), [word])

    def test_synonym_in_document_tags_and_body_matches(self):
        engine = SearchEngine([
            doc(1, "weekly digest", "notes", tags=("notebook",)),
            doc(2, "weekly digest", "shouji inside"),
        ])
        self.assertEqual(
            [r["id"] for r in engine.search("laptop")["results"]], [1])
        self.assertEqual(
            [r["id"] for r in engine.search("phone")["results"]], [2])

    def test_numbers_and_mixed_punctuation(self):
        self.assertEqual(normalize_query("laptop-2024/battery"),
                         ["laptop", "2024", "battery"])


class ScoringBoundaryTests(unittest.TestCase):
    def test_future_document_age_clamps_to_zero(self):
        engine = SearchEngine([doc(1, "laptop", updated_day=140)],
                              now_day=100)
        self.assertAlmostEqual(
            engine.search("laptop")["results"][0]["score"], 3.0, places=6)

    def test_score_rounded_to_six_decimals(self):
        engine = SearchEngine([doc(1, "laptop", updated_day=99,
                                   popularity=1.0)])
        score = engine.search("laptop")["results"][0]["score"]
        self.assertEqual(score, round(score, 6))
        self.assertAlmostEqual(score, 3.0 * 0.5 ** (1 / 30) + 0.05,
                               places=6)

    def test_negative_preference_lowers_score(self):
        engine = SearchEngine([
            doc(1, "laptop", tags=("travel",)),
            doc(2, "laptop", tags=("garden",)),
        ])
        ids = [r["id"] for r in engine.search(
            "laptop", preferences={"travel": -2.0})["results"]]
        self.assertEqual(ids, [2, 1])

    def test_limit_zero_returns_empty_with_ok_status(self):
        engine = SearchEngine(pool(3))
        payload = engine.search("laptop", limit=0)
        self.assertEqual(payload["results"], [])
        self.assertEqual(payload["status"], "ok")

    def test_card_only_recall_is_ok(self):
        engine = SearchEngine([], cards(2))
        payload = engine.search("laptop", limit=4)
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["results"])


class MixBoundaryTests(unittest.TestCase):
    def test_quota_above_limit_clamps(self):
        engine = SearchEngine(pool(4), cards(4))
        results = engine.search("laptop", limit=4, rec_quota=99)["results"]
        self.assertEqual(len(results), 4)
        self.assertTrue(all(r["source"] == "rec" for r in results))

    def test_negative_quota_clamps_to_zero(self):
        engine = SearchEngine(pool(4), cards(4))
        results = engine.search("laptop", limit=4, rec_quota=-2)["results"]
        self.assertTrue(all(r["source"] == "search" for r in results))

    def test_explicit_quota_partial_fill(self):
        engine = SearchEngine(pool(1), cards(6))
        results = engine.search("laptop", limit=6, rec_quota=3)["results"]
        self.assertEqual(len(results), 4)
        self.assertEqual(
            sum(1 for r in results if r["source"] == "rec"), 3)

    def test_default_quota_small_limits(self):
        engine = SearchEngine(pool(6), cards(6))
        results = engine.search("laptop", limit=3)["results"]
        self.assertEqual(len(results), 3)
        self.assertEqual(
            sum(1 for r in results if r["source"] == "rec"), 0)

    def test_result_never_exceeds_limit_or_repeats(self):
        engine = SearchEngine(pool(20), cards(20))
        for limit in (1, 2, 5, 9, 16):
            results = engine.search("laptop", limit=limit)["results"]
            self.assertLessEqual(len(results), limit)
            self.assertEqual(len({r["id"] for r in results}), len(results))

    def test_ineligible_card_stays_out(self):
        card = doc(101, "garden card", "soil", tags=("garden",), kind="rec")
        engine = SearchEngine(pool(6), [card])
        results = engine.search("laptop", limit=6)["results"]
        self.assertNotIn(101, [r["id"] for r in results])


class CacheBoundaryTests(unittest.TestCase):
    def test_preference_order_shares_entry(self):
        engine = SearchEngine(pool(4))
        engine.search("laptop", preferences={"travel": 1.0, "garden": 2.0})
        hit = engine.search(
            "laptop", preferences={"garden": 2.0, "travel": 1.0})
        self.assertTrue(hit["cache_hit"])

    def test_empty_query_not_cached(self):
        engine = SearchEngine(pool(2))
        engine.search("")
        engine.search("the and of")
        stats = engine.stats()
        self.assertEqual(stats["misses"], 0)
        self.assertEqual(stats["size"], 0)

    def test_no_recall_outcome_cached(self):
        engine = SearchEngine(pool(2))
        first = engine.search("camera")
        second = engine.search("xiangji")
        self.assertEqual(first["status"], "no_recall")
        self.assertTrue(second["cache_hit"])
        self.assertEqual(second["status"], "no_recall")

    def test_update_card_invalidates_result_entry(self):
        engine = SearchEngine(pool(6), cards(3))
        payload = engine.search("laptop", limit=6)
        card_ids = [r["id"] for r in payload["results"]
                    if r["source"] == "rec"]
        self.assertTrue(card_ids)
        dropped = engine.update_document(
            doc(card_ids[0], "garden card", "soil", kind="rec"))
        self.assertGreaterEqual(dropped, 1)
        self.assertFalse(engine.search("laptop", limit=6)["cache_hit"])

    def test_update_by_result_id_even_when_terms_change(self):
        engine = SearchEngine(pool(6))
        payload = engine.search("laptop", limit=3)
        top_id = payload["results"][0]["id"]
        dropped = engine.update_document(doc(top_id, "garden", "soil"))
        self.assertGreaterEqual(dropped, 1)
        refreshed = engine.search("laptop", limit=3)
        self.assertFalse(refreshed["cache_hit"])
        self.assertNotIn(top_id, [r["id"] for r in refreshed["results"]])

    def test_invalidation_count_reported_in_stats(self):
        engine = SearchEngine(pool(4))
        engine.search("laptop")
        engine.search("guide")
        dropped = engine.update_document(doc(1, "laptop guide", "laptop"))
        self.assertGreaterEqual(dropped, 1)
        self.assertGreaterEqual(engine.stats()["invalidations"], dropped)

    def test_capacity_one_thrash_recomputes(self):
        engine = SearchEngine(pool(3) + [doc(50, "phone guide", "phone")],
                              cache_capacity=1)
        first = engine.search("laptop")["results"]
        engine.search("phone")
        again = engine.search("laptop")
        self.assertFalse(again["cache_hit"])
        self.assertEqual(again["results"], first)
        self.assertEqual(engine.stats()["evictions"], 2)


if __name__ == "__main__":
    unittest.main()
