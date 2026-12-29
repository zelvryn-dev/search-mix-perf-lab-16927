import os
import sys
import unittest

sys.path.insert(0, os.environ.get(
    "SEARCHMIX_WORKSPACE",
    os.path.join(os.path.dirname(__file__), "..", "workspace")))

from searchmix.core import Document, FeatureVersionError, SearchEngine


def sample_engine(capacity=8):
    return SearchEngine([
        Document(1, "laptop guide", "laptop battery", updated_day=100),
        Document(2, "phone guide", "phone screen", updated_day=100),
        Document(3, "garden notes", "garden soil", updated_day=100),
        Document(4, "movie review", "movie ticket", updated_day=100),
    ], cache_capacity=capacity)


class CacheTests(unittest.TestCase):
    def test_repeat_query_hits_with_identical_results(self):
        engine = sample_engine()
        first = engine.search("laptop")
        second = engine.search("laptop")
        self.assertFalse(first["cache_hit"])
        self.assertTrue(second["cache_hit"])
        self.assertEqual(first["results"], second["results"])
        stats = engine.stats()
        self.assertEqual(stats["hits"], 1)
        self.assertEqual(stats["misses"], 1)

    def test_synonym_and_typo_share_canonical_entry(self):
        engine = sample_engine()
        engine.search("notebook")
        self.assertTrue(engine.search("laptop")["cache_hit"])
        self.assertTrue(engine.search("laptpo")["cache_hit"])
        self.assertTrue(engine.search("bijiben")["cache_hit"])

    def test_limit_is_part_of_key(self):
        engine = sample_engine()
        engine.search("laptop", limit=1)
        self.assertFalse(engine.search("laptop", limit=2)["cache_hit"])

    def test_preferences_are_part_of_key(self):
        engine = sample_engine()
        engine.search("laptop")
        self.assertFalse(engine.search(
            "laptop", preferences={"travel": 1.0})["cache_hit"])

    def test_quota_is_part_of_key(self):
        engine = sample_engine()
        engine.search("laptop")
        self.assertFalse(engine.search("laptop", rec_quota=0)["cache_hit"])

    def test_capacity_zero_disables_cache(self):
        engine = sample_engine(capacity=0)
        engine.search("laptop")
        self.assertFalse(engine.search("laptop")["cache_hit"])
        self.assertEqual(engine.stats()["size"], 0)

    def test_lru_eviction_order(self):
        engine = sample_engine(capacity=2)
        engine.search("laptop")
        engine.search("phone")
        engine.search("laptop")
        engine.search("garden")
        self.assertEqual(engine.stats()["evictions"], 1)
        self.assertTrue(engine.search("laptop")["cache_hit"])
        self.assertFalse(engine.search("phone")["cache_hit"])

    def test_evicted_query_recomputes_equal_to_direct(self):
        engine = sample_engine(capacity=1)
        direct = engine.search("laptop")["results"]
        engine.search("phone")
        recomputed = engine.search("laptop")
        self.assertFalse(recomputed["cache_hit"])
        self.assertEqual(recomputed["results"], direct)

    def test_update_invalidates_intersecting_entry(self):
        engine = sample_engine()
        engine.search("laptop")
        engine.search("garden")
        dropped = engine.update_document(
            Document(1, "laptop guide", "laptop keyboard", updated_day=100))
        self.assertGreaterEqual(dropped, 1)
        self.assertFalse(engine.search("laptop")["cache_hit"])
        self.assertTrue(engine.search("garden")["cache_hit"])

    def test_update_changes_subsequent_results(self):
        engine = sample_engine()
        self.assertEqual(engine.search("keyboard")["status"], "no_recall")
        engine.update_document(
            Document(1, "laptop keyboard", "keyboard", updated_day=100))
        result = engine.search("keyboard")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["results"][0]["id"], 1)

    def test_update_new_document_invalidates_no_recall_entry(self):
        engine = sample_engine()
        self.assertEqual(engine.search("camera")["status"], "no_recall")
        dropped = engine.update_document(
            Document(9, "camera lens", "camera", updated_day=100))
        self.assertGreaterEqual(dropped, 1)
        self.assertEqual(engine.search("camera")["status"], "ok")

    def test_stale_version_update_rejected_and_cache_kept(self):
        engine = sample_engine()
        engine.search("laptop")
        with self.assertRaises(FeatureVersionError):
            engine.update_document(Document(
                1, "laptop x", "laptop", updated_day=100,
                feature_version=2))
        self.assertTrue(engine.search("laptop")["cache_hit"])

    def test_stats_shape(self):
        engine = sample_engine(capacity=5)
        engine.search("laptop")
        stats = engine.stats()
        self.assertEqual(set(stats), {"hits", "misses", "evictions",
                                      "invalidations", "size", "capacity"})
        self.assertEqual(stats["capacity"], 5)
        self.assertEqual(stats["size"], 1)


if __name__ == "__main__":
    unittest.main()
