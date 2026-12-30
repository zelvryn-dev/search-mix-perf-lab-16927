import ast
import os
import pathlib
import sys
import threading
import unittest

WORKSPACE = os.environ.get(
    "SEARCHMIX_WORKSPACE",
    os.path.join(os.path.dirname(__file__), "..", "workspace"))
sys.path.insert(0, WORKSPACE)

from searchmix import http_service, pg_store, redis_cache, service
from searchmix.core import Document, SearchEngine


def small_service(env=None):
    docs = [
        Document(1, "laptop battery guide", "laptop battery notes",
                 tags=("laptop", "battery"), updated_day=100,
                 popularity=5.0),
        Document(2, "phone camera review", "phone camera digest",
                 tags=("phone", "camera"), updated_day=100,
                 popularity=4.0),
    ]
    cards = [Document(101, "laptop pick", "laptop card",
                      tags=("laptop",), updated_day=100, popularity=6.0,
                      kind="rec")]
    engine = SearchEngine(docs, cards)
    return service.SearchService(
        engine, docs, cards, store=None,
        cache=redis_cache.MemoryResultCache(), env=env or {})


class PgStoreOfflineTests(unittest.TestCase):
    def test_settings_and_unconfigured_health(self):
        settings = pg_store.pg_settings({})
        self.assertEqual(settings["host"], "")
        self.assertEqual(settings["database"], "searchmix")
        self.assertEqual(pg_store.postgres_health({}),
                         {"configured": False, "ok": False})
        self.assertIsNone(pg_store.open_pg_store({}))
        with self.assertRaises(ValueError):
            pg_store.connect_postgres({})

    def test_sync_corpus_without_store(self):
        summary = pg_store.sync_corpus(None, [], [])
        self.assertFalse(summary["synced"])


class RedisCacheOfflineTests(unittest.TestCase):
    def test_memory_cache_surface(self):
        cache = redis_cache.open_cache({})
        try:
            self.assertTrue(cache.ping())
            self.assertTrue(cache.setex("k", 60, "v"))
            self.assertEqual(cache.get("k"), "v")
            self.assertGreater(cache.ttl("k"), 0)
            self.assertEqual(cache.sadd("s", "a", "b"), 2)
            self.assertEqual(cache.smembers("s"), ["a", "b"])
            self.assertEqual(cache.delete("k", "s"), 2)
            self.assertIsNone(cache.get("k"))
        finally:
            cache.close()

    def test_unconfigured_health(self):
        self.assertEqual(redis_cache.cache_health({}),
                         {"configured": False, "ok": False})
        with self.assertRaises(ValueError):
            redis_cache.RedisResultCache({})

    def test_cache_search_payload_writes_once_and_reads_back(self):
        cache = redis_cache.MemoryResultCache()
        payload = {"status": "ok", "normalized_terms": ["laptop"],
                   "results": [{"id": 1, "score": 3.0,
                                "source": "search", "title": "x"}]}
        summary = redis_cache.cache_search_payload(cache, payload, limit=5)
        self.assertEqual(summary["result_ids"], [1])
        self.assertEqual(summary["terms"], ["laptop"])
        self.assertGreater(summary["ttl_seconds"], 0)
        removed = redis_cache.invalidate_cached_payload(
            cache, ["laptop"], limit=5)
        self.assertEqual(removed, 2)
        cache.close()


class HttpServiceTests(unittest.TestCase):
    def test_dispatch_search_stats_upsert(self):
        wired = small_service()
        dispatch = wired.dispatch()
        status, payload = dispatch(
            "POST", "/search", {"query": "laptop", "limit": 5})
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertIn("cached", payload)
        status, payload = dispatch("GET", "/stats", {})
        self.assertEqual(status, 200)
        self.assertEqual(payload["documents"], 2)
        status, payload = dispatch("POST", "/documents", {
            "id": 3, "title": "travel hotel guide", "body": "travel",
            "tags": ["travel"], "updated_day": 100, "popularity": 1.0})
        self.assertEqual(status, 201)
        self.assertEqual(payload["document"]["id"], 3)
        status, _payload = dispatch("GET", "/nope", {})
        self.assertEqual(status, 404)
        wired.close()

    def test_real_tcp_health_and_search(self):
        wired = small_service()
        server = http_service.make_server(
            "127.0.0.1", 0, wired.dispatch(), health_fn=wired.health)
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        try:
            base = "http://127.0.0.1:%d" % server.server_address[1]
            status, payload = http_service.probe_http(base)
            self.assertEqual(status, 200)
            self.assertEqual(payload["status"], "ok")
            self.assertFalse(payload["postgres"]["configured"])
            status, payload = http_service.probe_http(
                base, "/search", {"query": "laptop", "limit": 5})
            self.assertEqual(status, 200)
            self.assertEqual(payload["status"], "ok")
        finally:
            server.shutdown()
            server.server_close()
            wired.close()

    def test_pipeline_summary_covers_sibling_modules(self):
        wired = service.build_service(env={}, n_docs=30, n_recs=5)
        try:
            payload = wired.search("laptop battery", limit=5)
            summary = service.pipeline_summary(
                wired, "laptop battery", payload, limit=5)
            for key in ("page_total", "cursor_round_trip", "partition",
                        "memory_cache_hit", "migration_plan", "topics",
                        "bench_line", "health_status", "cached",
                        "postgres", "redis"):
                self.assertIn(key, summary)
            probe = service.ephemeral_health_probe(wired)
            self.assertEqual(probe["status"], 200)
        finally:
            wired.close()


class ModuleGraphTests(unittest.TestCase):
    def test_no_orphan_modules_from_cli_entry(self):
        package = pathlib.Path(WORKSPACE) / "searchmix"
        modules = {p.stem for p in package.glob("*.py")}
        graph = {}
        for path in package.glob("*.py"):
            tree = ast.parse(path.read_text())
            edges = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level == 1 \
                        and node.module:
                    edges.add(node.module.split(".")[0])
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.startswith("searchmix."):
                            edges.add(alias.name.split(".")[1])
            graph[path.stem] = edges & modules
        seen = set()
        stack = ["__init__", "__main__", "cli"]
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            stack.extend(graph.get(current, ()))
        self.assertEqual(modules - seen, set())


if __name__ == "__main__":
    unittest.main()
