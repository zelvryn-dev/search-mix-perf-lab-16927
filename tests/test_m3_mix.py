import os
import sys
import unittest

sys.path.insert(0, os.environ.get(
    "SEARCHMIX_WORKSPACE",
    os.path.join(os.path.dirname(__file__), "..", "workspace")))

from searchmix.core import Document, SearchEngine


def docs(count, start=1):
    return [Document(i, "laptop guide", "laptop", updated_day=100,
                     popularity=float(100 - i))
            for i in range(start, start + count)]


def cards(count, start=101):
    return [Document(i, "laptop card", "laptop", updated_day=100,
                     popularity=float(100 - (i - 100)), kind="rec")
            for i in range(start, start + count)]


class MixTests(unittest.TestCase):
    def test_default_quota_limit_eight(self):
        engine = SearchEngine(docs(8), cards(4))
        results = engine.search("laptop", limit=8)["results"]
        self.assertEqual(len(results), 8)
        self.assertEqual(sum(1 for r in results if r["source"] == "rec"), 2)
        self.assertEqual(sum(1 for r in results if r["source"] == "search"), 6)

    def test_default_quota_limit_ten(self):
        engine = SearchEngine(docs(12), cards(6))
        results = engine.search("laptop", limit=10)["results"]
        self.assertEqual(sum(1 for r in results if r["source"] == "rec"), 2)

    def test_cards_interleave_not_clustered_at_end(self):
        engine = SearchEngine(docs(8), cards(4))
        results = engine.search("laptop", limit=8)["results"]
        rec_positions = [i for i, r in enumerate(results)
                         if r["source"] == "rec"]
        self.assertTrue(rec_positions, "expected at least one card")
        first_rec = rec_positions[0]
        self.assertLessEqual(first_rec, 4)
        self.assertEqual(results[-1]["source"], "search")

    def test_explicit_quota_zero(self):
        engine = SearchEngine(docs(6), cards(4))
        results = engine.search("laptop", limit=6, rec_quota=0)["results"]
        self.assertTrue(all(r["source"] == "search" for r in results))

    def test_explicit_quota_is_hard_cap(self):
        engine = SearchEngine(docs(2), cards(6))
        results = engine.search("laptop", limit=8, rec_quota=2)["results"]
        self.assertEqual(len(results), 4)
        self.assertEqual(sum(1 for r in results if r["source"] == "rec"), 2)

    def test_adaptive_fill_when_search_short(self):
        engine = SearchEngine(docs(2), cards(6))
        results = engine.search("laptop", limit=8)["results"]
        self.assertEqual(len(results), 8)
        self.assertEqual(sum(1 for r in results if r["source"] == "rec"), 6)

    def test_search_fills_when_cards_short(self):
        engine = SearchEngine(docs(10), cards(1))
        results = engine.search("laptop", limit=8)["results"]
        self.assertEqual(len(results), 8)
        self.assertEqual(sum(1 for r in results if r["source"] == "rec"), 1)

    def test_empty_recommendations(self):
        engine = SearchEngine(docs(5), [])
        results = engine.search("laptop", limit=5)["results"]
        self.assertEqual(len(results), 5)
        self.assertTrue(all(r["source"] == "search" for r in results))

    def test_dedup_keeps_highest_and_refills(self):
        search_docs = docs(6)
        shared_card = Document(1, "laptop laptop card", "laptop",
                               tags=("laptop",), updated_day=100,
                               popularity=200.0, kind="rec")
        engine = SearchEngine(search_docs, [shared_card] + cards(3))
        results = engine.search("laptop", limit=6)["results"]
        ids = [r["id"] for r in results]
        self.assertEqual(len(ids), len(set(ids)))
        kept = [r for r in results if r["id"] == 1]
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["source"], "rec")
        self.assertEqual(len(results), 6)

    def test_dedup_tie_keeps_search_entry(self):
        shared_doc = Document(1, "laptop", "laptop", updated_day=100,
                              popularity=90.0)
        shared_card = Document(1, "laptop", "laptop", updated_day=100,
                               popularity=90.0, kind="rec")
        others = [Document(i, "laptop", "laptop", updated_day=100)
                  for i in range(2, 7)]
        engine = SearchEngine([shared_doc] + others,
                              [shared_card] + cards(3))
        results = engine.search("laptop", limit=6)["results"]
        kept = [r for r in results if r["id"] == 1]
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["source"], "search")

    def test_card_eligible_by_preference_only(self):
        card = Document(101, "garden card", "soil", tags=("travel",),
                        updated_day=100, kind="rec")
        engine = SearchEngine(docs(6), [card])
        results = engine.search("laptop", limit=6,
                                preferences={"travel": 3.0})["results"]
        self.assertIn(101, [r["id"] for r in results])

    def test_source_order_preserved(self):
        engine = SearchEngine(docs(8), cards(4))
        results = engine.search("laptop", limit=8)["results"]
        search_ids = [r["id"] for r in results if r["source"] == "search"]
        rec_ids = [r["id"] for r in results if r["source"] == "rec"]
        self.assertEqual(search_ids, sorted(search_ids))
        self.assertEqual(rec_ids, sorted(rec_ids))


if __name__ == "__main__":
    unittest.main()
