import os
import sys
import unittest

sys.path.insert(0, os.environ.get(
    "SEARCHMIX_WORKSPACE",
    os.path.join(os.path.dirname(__file__), "..", "workspace")))

from searchmix.core import Document, FeatureVersionError, SearchEngine


def doc(doc_id, title, body="", tags=(), updated_day=100, popularity=0.0, **kw):
    return Document(doc_id, title, body, tags=tags,
                    updated_day=updated_day, popularity=popularity, **kw)


class RecallScoringTests(unittest.TestCase):
    def test_title_hit_outranks_body_hit(self):
        engine = SearchEngine([
            doc(1, "weekly digest", "laptop inside"),
            doc(2, "laptop digest", "weekly inside"),
        ])
        ids = [r["id"] for r in engine.search("laptop")["results"]]
        self.assertEqual(ids, [2, 1])

    def test_tag_hit_outranks_body_hit(self):
        engine = SearchEngine([
            doc(1, "weekly digest", "laptop inside"),
            doc(2, "weekly digest", "inside", tags=("laptop",)),
        ])
        ids = [r["id"] for r in engine.search("laptop")["results"]]
        self.assertEqual(ids, [2, 1])

    def test_title_hit_outranks_tag_hit(self):
        engine = SearchEngine([
            doc(1, "weekly digest", "inside", tags=("laptop",)),
            doc(2, "laptop digest", "inside"),
        ])
        ids = [r["id"] for r in engine.search("laptop")["results"]]
        self.assertEqual(ids, [2, 1])

    def test_exact_score_formula_fresh_document(self):
        engine = SearchEngine([doc(1, "laptop", "laptop", tags=("laptop",),
                                   popularity=10.0)])
        result = engine.search("laptop", preferences={"laptop": 1.0})
        self.assertAlmostEqual(result["results"][0]["score"],
                               3.0 + 2.0 + 1.0 + 0.8 + 0.5, places=6)

    def test_recency_decay_direction_and_amount(self):
        engine = SearchEngine([
            doc(1, "laptop", updated_day=70),
            doc(2, "laptop", updated_day=100),
        ])
        results = engine.search("laptop")["results"]
        self.assertEqual([r["id"] for r in results], [2, 1])
        self.assertAlmostEqual(results[0]["score"], 3.0, places=6)
        self.assertAlmostEqual(results[1]["score"], 1.5, places=6)

    def test_preference_boost_reorders(self):
        engine = SearchEngine([
            doc(1, "laptop", tags=("garden",)),
            doc(2, "laptop", tags=("travel",)),
        ])
        plain = [r["id"] for r in engine.search("laptop")["results"]]
        boosted = [r["id"] for r in engine.search(
            "laptop", preferences={"travel": 2.0})["results"]]
        self.assertEqual(plain, [1, 2])
        self.assertEqual(boosted, [2, 1])

    def test_popularity_breaks_text_tie(self):
        engine = SearchEngine([
            doc(1, "laptop", popularity=0.0),
            doc(2, "laptop", popularity=4.0),
        ])
        ids = [r["id"] for r in engine.search("laptop")["results"]]
        self.assertEqual(ids, [2, 1])

    def test_all_tie_orders_by_id_ascending(self):
        engine = SearchEngine([doc(9, "laptop"), doc(3, "laptop"),
                               doc(5, "laptop")])
        ids = [r["id"] for r in engine.search("laptop")["results"]]
        self.assertEqual(ids, [3, 5, 9])

    def test_multi_term_recall_sums_fields(self):
        engine = SearchEngine([
            doc(1, "laptop", "battery"),
            doc(2, "laptop battery", ""),
        ])
        results = engine.search("laptop battery")["results"]
        self.assertEqual(results[0]["id"], 2)
        self.assertGreater(results[0]["score"], results[1]["score"])

    def test_preference_alone_does_not_recall(self):
        engine = SearchEngine([doc(1, "garden notes", tags=("travel",))])
        result = engine.search("laptop", preferences={"travel": 5.0})
        self.assertEqual(result["status"], "no_recall")
        self.assertEqual(result["results"], [])

    def test_no_recall_status(self):
        engine = SearchEngine([doc(1, "garden notes", "soil water")])
        result = engine.search("laptop")
        self.assertEqual(result["status"], "no_recall")

    def test_stale_document_version_rejected(self):
        with self.assertRaises(FeatureVersionError):
            SearchEngine([doc(1, "laptop", feature_version=2)])

    def test_stale_rec_version_rejected(self):
        with self.assertRaises(FeatureVersionError):
            SearchEngine([], [doc(1, "laptop", kind="rec",
                                  feature_version=9)])

    def test_stale_request_version_rejected(self):
        engine = SearchEngine([doc(1, "laptop")])
        with self.assertRaises(FeatureVersionError):
            engine.search("laptop", feature_version=2)

    def test_limit_respected(self):
        engine = SearchEngine([doc(i, "laptop") for i in range(1, 12)])
        self.assertEqual(len(engine.search("laptop", limit=4)["results"]), 4)


if __name__ == "__main__":
    unittest.main()
