import io
import json
import os
import sys
import unittest

WORKSPACE = os.environ.get(
    "SEARCHMIX_WORKSPACE",
    os.path.join(os.path.dirname(__file__), "..", "workspace"))
sys.path.insert(0, WORKSPACE)

from searchmix import cache_store, cli, config, metrics, pagination
from searchmix import reporting, serialization, storage, validation
from searchmix.core import Document, SearchEngine, normalize_query
from searchmix.corpus import corpus_topic_counts, popularity_summary


class ConfigTests(unittest.TestCase):
    def test_engine_config_defaults_and_validation(self):
        cfg = config.EngineConfig().validate()
        self.assertEqual(cfg.cache_capacity, 128)
        self.assertEqual(cfg.now_day, 100)
        with self.assertRaises(ValueError):
            config.EngineConfig(cache_capacity=-1).validate()
        with self.assertRaises(ValueError):
            config.EngineConfig(default_limit=0).validate()

    def test_engine_config_from_env(self):
        cfg = config.engine_config_from_env(
            {"SEARCHMIX_CACHE_CAPACITY": "7", "SEARCHMIX_NOW_DAY": "42"})
        self.assertEqual(cfg.cache_capacity, 7)
        self.assertEqual(cfg.now_day, 42)
        with self.assertRaises(ValueError):
            config.engine_config_from_env({"SEARCHMIX_NOW_DAY": "soon"})

    def test_bench_and_service_config_from_env(self):
        bench = config.bench_config_from_env({"SEARCHMIX_DOCS": "50"})
        self.assertEqual(bench.n_docs, 50)
        self.assertEqual(bench.p95_budget_ms, 35.0)
        service = config.service_config_from_env(
            {"DATABASE_URL": "postgres://u:p@db:5432/searchmix",
             "REDIS_URL": "redis://cache:6379/2"})
        self.assertEqual(service.cache_ttl_seconds, 300)
        with self.assertRaises(ValueError):
            config.service_config_from_env({"DATABASE_URL": "mysql://x/y"})
        lines = config.describe_config(
            config.EngineConfig(), bench, service)
        self.assertEqual(len(lines), 3)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.doc = Document(5, "laptop guide", "laptop body",
                            tags=("laptop", "battery"), updated_day=90,
                            popularity=3.5)

    def test_upsert_statement_shape(self):
        sql, params = storage.upsert_record_statement(self.doc)
        self.assertIn("INSERT INTO documents", sql)
        self.assertIn("ON CONFLICT (id) DO UPDATE", sql)
        self.assertEqual(sql.count("%s"), len(params))
        self.assertNotIn("laptop guide", sql)
        card_sql, _ = storage.upsert_record_statement(
            Document(9, "card", "body", kind="rec"))
        self.assertIn("recommendation_cards", card_sql)

    def test_select_statements(self):
        sql, params = storage.select_records_statement(
            "doc", limit=10, after_id=3)
        self.assertIn("WHERE id > %s", sql)
        self.assertIn("ORDER BY id ASC", sql)
        self.assertEqual(params, (3, 10))
        sql, params = storage.select_record_statement("rec", 9)
        self.assertIn("recommendation_cards", sql)
        self.assertEqual(params, (9,))
        sql, params = storage.records_by_tag_statement("doc", "laptop")
        self.assertIn("tags @>", sql)
        self.assertEqual(params[0], "laptop")

    def test_query_log_and_cache_statements(self):
        sql, params = storage.insert_query_log_statement(
            "laptop", ["laptop"], "ok", 3, False, 1.25)
        self.assertIn("INSERT INTO query_log", sql)
        self.assertEqual(params[2], "ok")
        sql, params = storage.recent_query_log_statement(5)
        self.assertEqual(params, (5,))
        sql, params = storage.query_status_counts_statement()
        self.assertIn("GROUP BY status", sql)
        self.assertEqual(params, ())

    def test_row_mapping_round_trip(self):
        row = storage.document_to_row(self.doc)
        rebuilt = storage.row_to_document(row)
        self.assertEqual(rebuilt.id, self.doc.id)
        self.assertEqual(rebuilt.tags, self.doc.tags)
        sequence = (5, "laptop guide", "laptop body", ["laptop", "battery"],
                    90, 3.5, 3)
        self.assertEqual(storage.row_to_document(sequence).title,
                         "laptop guide")

    def test_database_url_helpers(self):
        fields = storage.parse_database_url(
            "postgres://searchmix:secret@db:5433/searchmix?sslmode=disable")
        self.assertEqual(fields["host"], "db")
        self.assertEqual(fields["port"], 5433)
        self.assertEqual(fields["database"], "searchmix")
        redacted = storage.redacted_database_url(
            "postgres://searchmix:secret@db:5432/searchmix")
        self.assertNotIn("secret", redacted)
        built = storage.build_database_url("db", 5432, "searchmix", "u")
        self.assertTrue(built.startswith("postgres://u@db:5432/searchmix"))
        with self.assertRaises(ValueError):
            storage.parse_database_url("sqlite:///tmp/x.db")

    def test_schema_and_migrations(self):
        joined = "\n".join(storage.SCHEMA_STATEMENTS)
        for table in ("documents", "recommendation_cards", "query_log",
                      "cache_entries"):
            self.assertIn(table, joined)
        self.assertEqual(storage.migration_plan(), ["001_schema"])
        self.assertEqual(storage.migration_plan(["001_schema"]), [])


class CacheStoreTests(unittest.TestCase):
    def test_key_shape_and_stability(self):
        key = cache_store.build_cache_key(
            ["laptop"], 10, {"travel": 1.0, "garden": 2.0}, None)
        same = cache_store.build_cache_key(
            ["laptop"], 10, {"garden": 2.0, "travel": 1.0}, None)
        self.assertEqual(key, same)
        other = cache_store.build_cache_key(["laptop"], 5, {}, None)
        self.assertNotEqual(key, other)
        digest = cache_store.hashed_cache_key(["laptop"], 10)
        self.assertTrue(digest.startswith("searchmix:v2:"))

    def test_memory_store_expiry_and_eviction(self):
        clock = [100.0]
        store = cache_store.MemoryCacheStore(
            capacity=2, ttl_seconds=10, clock=lambda: clock[0])
        self.assertIsNone(store.get("a"))
        store.set("a", {"v": 1})
        self.assertEqual(store.get("a"), {"v": 1})
        clock[0] += 11
        self.assertIsNone(store.get("a"))
        store.set("a", 1)
        store.set("b", 2)
        store.set("c", 3)
        stats = store.stats()
        self.assertEqual(stats["size"], 2)
        self.assertEqual(stats["evictions"], 1)
        self.assertTrue(store.delete("b"))
        self.assertEqual(store.clear(), 1)

    def test_memory_store_zero_capacity(self):
        store = cache_store.MemoryCacheStore(capacity=0)
        self.assertFalse(store.set("a", 1))
        self.assertIsNone(store.get("a"))

    def test_redis_command_builders(self):
        store = cache_store.RedisCacheStore("redis://cache:6379/2")
        self.assertEqual(store.ping_command(), ("PING",))
        command = store.set_command("k", {"a": 1}, ttl_seconds=60)
        self.assertEqual(command[0], "SET")
        self.assertEqual(command[-2:], ("EX", "60"))
        self.assertEqual(json.loads(command[2]), {"a": 1})
        self.assertEqual(store.health()["database"], 2)
        with self.assertRaises(ValueError):
            cache_store.parse_redis_url("http://cache/")


class MetricsTests(unittest.TestCase):
    def test_percentiles_and_buckets(self):
        samples = [float(i) for i in range(1, 101)]
        self.assertEqual(metrics.percentile(samples, 0.95), 95.0)
        self.assertEqual(metrics.percentile([], 0.95), 0.0)
        summary = metrics.latency_summary(samples)
        self.assertEqual(summary["count"], 100)
        self.assertEqual(summary["max_ms"], 100.0)
        buckets = metrics.bucket_counts([0.5, 3.0, 40.0, 900.0])
        self.assertEqual(sum(buckets.values()), 4)
        self.assertEqual(buckets["overflow"], 1)

    def test_query_metrics_summary(self):
        recorder = metrics.QueryMetrics()
        recorder.record("ok", [{"source": "search"}, {"source": "rec"}],
                        cache_hit=True, latency_ms=2.0)
        recorder.record("no_recall", [], latency_ms=1.0)
        summary = recorder.summary()
        self.assertEqual(summary["queries"], 2)
        self.assertEqual(summary["cache_hit_rate"], 0.5)
        self.assertEqual(summary["sources"], {"rec": 1, "search": 1})
        recorder.reset()
        self.assertEqual(recorder.summary()["queries"], 0)

    def test_budget_verdict(self):
        verdict = metrics.budget_verdict(
            {"p95_ms": 20.0, "throughput_qps": 900.0, "peak_mib": 10.0},
            35.0, 400.0, 256.0)
        self.assertTrue(all(verdict.values()))
        verdict = metrics.budget_verdict(
            {"p95_ms": 40.0, "throughput_qps": 900.0, "peak_mib": 10.0},
            35.0, 400.0, 256.0)
        self.assertFalse(verdict["p95_within_budget"])


class SerializationTests(unittest.TestCase):
    def test_document_round_trip(self):
        doc = Document(3, "phone review", "phone body", tags=("phone",),
                       updated_day=80, popularity=2.5)
        payload = serialization.document_to_dict(doc)
        self.assertEqual(serialization.document_from_dict(payload), doc)
        text = serialization.documents_to_json([doc])
        self.assertEqual(serialization.documents_from_json(text), [doc])
        with self.assertRaises(ValueError):
            serialization.document_from_dict({"title": "x"})
        with self.assertRaises(ValueError):
            serialization.documents_from_json(
                '{"schema_version": 99, "documents": []}')

    def test_json_lines(self):
        rows = [{"a": 1}, {"b": 2}]
        text = serialization.dump_json_lines(rows)
        self.assertEqual(serialization.load_json_lines(text), rows)

    def test_fixture_files_load(self):
        folder = os.path.join(WORKSPACE, "fixtures")
        documents = serialization.load_fixture_documents(
            os.path.join(folder, "sample_documents.json"))
        queries = serialization.load_fixture_queries(
            os.path.join(folder, "sample_queries.json"))
        self.assertGreaterEqual(len(documents), 4)
        self.assertGreaterEqual(len(queries), 3)


class ValidationPaginationTests(unittest.TestCase):
    def test_validate_document(self):
        doc = Document(1, "laptop", "body", tags=("laptop",))
        self.assertIs(validation.validate_document(doc), doc)
        with self.assertRaises(ValueError):
            validation.validate_document(Document(1, "  ", "body"))
        with self.assertRaises(ValueError):
            validation.validate_document(
                Document(1, "laptop", "body", kind="other"))
        with self.assertRaises(ValueError):
            validation.validate_documents([doc, doc])

    def test_clamps_and_preferences(self):
        self.assertEqual(validation.clamp_limit(None), 10)
        self.assertEqual(validation.clamp_limit(500), 100)
        self.assertEqual(validation.clamp_limit(-3), 0)
        self.assertIsNone(validation.clamp_quota(None, 10))
        self.assertEqual(validation.clamp_quota(99, 10), 10)
        self.assertEqual(validation.clamp_quota(-1, 10), 0)
        self.assertEqual(
            validation.validate_preferences({"travel": 1}), {"travel": 1.0})
        with self.assertRaises(ValueError):
            validation.validate_preferences({"travel": float("inf")})

    def test_offset_paging(self):
        page = pagination.page_slice(list(range(25)), page=2, page_size=10)
        self.assertEqual(page["items"], list(range(10, 20)))
        self.assertEqual(page["total_pages"], 3)
        self.assertTrue(page["has_next"])
        with self.assertRaises(ValueError):
            pagination.page_slice([1], page=0)

    def test_cursor_paging_walks_ties(self):
        entries = [{"id": i, "score": 5.0} for i in range(1, 8)]
        first = pagination.cursor_page(entries, page_size=3)
        self.assertEqual([e["id"] for e in first["items"]], [1, 2, 3])
        second = pagination.cursor_page(
            entries, cursor=first["next_cursor"], page_size=3)
        self.assertEqual([e["id"] for e in second["items"]], [4, 5, 6])
        with self.assertRaises(ValueError):
            pagination.decode_cursor("not-a-cursor")


class ReportingCliTests(unittest.TestCase):
    def test_corpus_report_and_formats(self):
        docs = [Document(1, "laptop guide", "laptop", tags=("laptop",),
                         updated_day=90),
                Document(2, "phone guide", "phone", tags=("phone",),
                         updated_day=80)]
        cards = [Document(101, "laptop card", "laptop", tags=("laptop",),
                          kind="rec")]
        report = reporting.corpus_report(docs, cards)
        self.assertEqual(report["documents"], 2)
        self.assertEqual(report["topics"], {"laptop": 1, "phone": 1})
        text = reporting.format_corpus_report(report)
        self.assertIn("documents 2", text)
        payload = SearchEngine(docs, cards).search("laptop", limit=2)
        rendered = reporting.format_search_result(payload)
        self.assertIn("status ok", rendered)
        self.assertEqual(corpus_topic_counts(docs),
                         {"laptop": 1, "phone": 1})
        self.assertEqual(popularity_summary(docs)["count"], 2)

    def test_health_report_shape(self):
        report = reporting.health_report(
            config.EngineConfig(), config.ServiceConfig(), 10, 2,
            {"size": 3})
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["cache_size"], 3)

    def test_cli_health_and_fixtures(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["health"], out=out), 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["status"], "ok")
        self.assertNotIn("searchmix:searchmix", payload["database"])
        out = io.StringIO()
        self.assertEqual(cli.main(["fixtures"], out=out), 0)
        payload = json.loads(out.getvalue())
        self.assertGreaterEqual(payload["documents"], 4)

    def test_cli_schema_and_corpus(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["schema"], out=out), 0)
        self.assertIn("CREATE TABLE IF NOT EXISTS documents", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["--docs", "20", "--recs", "5", "corpus"],
                                  out=out), 0)
        self.assertIn("documents 20", out.getvalue())

    def test_normalize_query_stable_shape(self):
        self.assertEqual(normalize_query("The Laptop, laptop!"), ["laptop"])
        self.assertEqual(normalize_query(""), [])
        self.assertEqual(normalize_query(None), [])


if __name__ == "__main__":
    unittest.main()
