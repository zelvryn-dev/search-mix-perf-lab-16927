import os
import sys
import unittest

sys.path.insert(0, os.environ.get(
    "SEARCHMIX_WORKSPACE",
    os.path.join(os.path.dirname(__file__), "..", "workspace")))

from searchmix.core import Document, SearchEngine, normalize_query


class QueryUnderstandingTests(unittest.TestCase):
    def test_synonym_maps_to_canonical(self):
        self.assertEqual(normalize_query("notebook"), ["laptop"])
        self.assertEqual(normalize_query("cellphone"), ["phone"])
        self.assertEqual(normalize_query("film"), ["movie"])

    def test_pinyin_alias_maps_to_canonical(self):
        self.assertEqual(normalize_query("bijiben"), ["laptop"])
        self.assertEqual(normalize_query("shouji"), ["phone"])
        self.assertEqual(normalize_query("paobu"), ["running"])

    def test_typo_transposition_corrected(self):
        self.assertEqual(normalize_query("laptpo"), ["laptop"])
        self.assertEqual(normalize_query("phnoe"), ["phone"])

    def test_typo_deletion_and_substitution_corrected(self):
        self.assertEqual(normalize_query("laptp"), ["laptop"])
        self.assertEqual(normalize_query("movje"), ["movie"])

    def test_stopwords_removed(self):
        self.assertEqual(normalize_query("the laptop and the phone"),
                         ["laptop", "phone"])

    def test_case_and_punctuation_ignored(self):
        self.assertEqual(normalize_query("LAPTOP, Battery!"),
                         ["laptop", "battery"])

    def test_duplicate_terms_count_once(self):
        self.assertEqual(normalize_query("laptop notebook bijiben laptop"),
                         ["laptop"])

    def test_unknown_term_survives(self):
        self.assertEqual(normalize_query("xylophone"), ["xylophone"])

    def test_short_term_not_corrected(self):
        self.assertEqual(normalize_query("cat"), ["cat"])

    def test_empty_and_stopword_only_queries(self):
        engine = SearchEngine([Document(1, "laptop guide", "laptop body")])
        for query in ("", "   ", "the and of", "!!!"):
            result = engine.search(query)
            self.assertEqual(result["status"], "empty_query", query)
            self.assertEqual(result["results"], [])
            self.assertEqual(result["normalized_terms"], [])

    def test_synonym_query_recalls_canonical_document(self):
        engine = SearchEngine([Document(7, "laptop battery", "notes",
                                        updated_day=100)])
        result = engine.search("notebook")
        self.assertEqual([r["id"] for r in result["results"]], [7])

    def test_canonical_query_recalls_synonym_document(self):
        engine = SearchEngine([Document(8, "notebook battery", "notes",
                                        updated_day=100)])
        result = engine.search("laptop")
        self.assertEqual([r["id"] for r in result["results"]], [8])


if __name__ == "__main__":
    unittest.main()
