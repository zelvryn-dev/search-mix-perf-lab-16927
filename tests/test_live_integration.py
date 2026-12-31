"""Live integration checks against real Postgres, Redis and HTTP.

These run whenever REQUIRE_LIVE_INFRA=1 or PGHOST is present, which
is always true inside the compose verify service. They talk to the
infrastructure directly with the native pg8000 and redis clients
plus urllib, independent of the application modules, so a paper
implementation cannot pass: rows must land in Postgres, keys with
TTLs must exist in Redis with command counters growing, and the API
must answer over real TCP with the evolved search behavior.
"""
import json
import os
import pathlib
import sys
import time
import unittest
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]
                       / "workspace"))

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))


def http_json(method, url, body=None):
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(
                response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class LiveIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pg8000.dbapi
        import redis

        cls.pg = pg8000.dbapi.connect(
            host=os.environ["PGHOST"],
            port=int(os.environ.get("PGPORT") or 5432),
            database=os.environ.get("PGDATABASE") or "searchmix",
            user=os.environ.get("PGUSER") or "searchmix",
            password=os.environ.get("PGPASSWORD") or None,
            timeout=5)
        cls.redis = redis.Redis(
            host=os.environ["REDIS_HOST"],
            port=int(os.environ.get("REDIS_PORT") or 6379),
            decode_responses=True,
            socket_connect_timeout=5, socket_timeout=5)
        cls.api = (os.environ.get("API_BASE_URL")
                   or "http://api:8080").rstrip("/")
        cls.doc_id = 900000 + int(uuid.uuid4().hex[:6], 16) % 90000
        deadline = time.monotonic() + 60
        while True:
            try:
                status, payload = http_json("GET", cls.api + "/health")
                if status == 200 and payload.get("status") == "ok":
                    break
            except Exception:
                pass
            if time.monotonic() >= deadline:
                raise AssertionError("api did not become healthy")
            time.sleep(1)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.redis.close()
        finally:
            cls.pg.close()

    def pg_one(self, sql, params=()):
        cursor = self.pg.cursor()
        try:
            cursor.execute(sql, params)
            return cursor.fetchone()
        finally:
            cursor.close()

    def test_postgres_schema_and_seed_rows(self):
        row = self.pg_one("SELECT 1")
        self.assertEqual(int(row[0]), 1)
        cursor = self.pg.cursor()
        try:
            cursor.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' ORDER BY table_name")
            tables = [r[0] for r in cursor.fetchall()]
        finally:
            cursor.close()
        for table in ("cache_entries", "documents", "query_log",
                      "recommendation_cards"):
            self.assertIn(table, tables)
        seed = self.pg_one(
            "SELECT COUNT(*) FROM documents WHERE id IN (1, 2, 3, 4, 5)")
        self.assertGreaterEqual(int(seed[0]), 5)
        cards = self.pg_one("SELECT COUNT(*) FROM recommendation_cards")
        self.assertGreaterEqual(int(cards[0]), 3)

    def test_http_health_probes_dependencies(self):
        status, payload = http_json("GET", self.api + "/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["postgres"]["configured"])
        self.assertTrue(payload["postgres"]["ok"])
        self.assertTrue(payload["redis"]["configured"])
        self.assertTrue(payload["redis"]["ok"])

    def test_http_search_lands_in_postgres_and_redis(self):
        before = int(self.redis.info("stats")["total_commands_processed"])
        log_before = int(self.pg_one(
            "SELECT COUNT(*) FROM query_log")[0])
        status, payload = http_json("POST", self.api + "/search", {
            "query": "notebook battery", "limit": 5})
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["normalized_terms"],
                         ["laptop", "battery"])
        self.assertTrue(payload["results"])
        self.assertIn("query_log_id", payload)
        self.assertGreater(int(payload["query_log_id"]), 0)

        log_after = int(self.pg_one(
            "SELECT COUNT(*) FROM query_log")[0])
        self.assertGreater(log_after, log_before)
        row = self.pg_one(
            "SELECT raw_query, status, result_count FROM query_log "
            "WHERE id = %s", (int(payload["query_log_id"]),))
        self.assertEqual(row[0], "notebook battery")
        self.assertEqual(row[1], "ok")
        self.assertEqual(int(row[2]), len(payload["results"]))

        key = payload["cached"]["key"]
        cached = self.redis.get(key)
        self.assertIsNotNone(cached)
        stored = json.loads(cached)
        self.assertEqual(stored["normalized_terms"],
                         ["laptop", "battery"])
        ttl = self.redis.ttl(key)
        self.assertGreater(ttl, 0)
        self.assertLessEqual(ttl, 300)
        self.assertEqual(
            self.redis.smembers(payload["cached"]["term_index_key"]),
            {"laptop", "battery"})
        self.assertTrue(self.redis.ping())
        after = int(self.redis.info("stats")["total_commands_processed"])
        self.assertGreater(after, before)

    def test_http_document_upsert_round_trip(self):
        status, payload = http_json("POST", self.api + "/documents", {
            "id": self.doc_id, "title": "laptop battery live guide",
            "body": "laptop battery screen live notes",
            "tags": ["laptop", "battery"], "updated_day": 100,
            "popularity": 9.5, "feature_version": 3, "kind": "doc"})
        self.assertEqual(status, 201)
        self.assertEqual(payload["document"]["id"], self.doc_id)
        self.assertEqual(int(payload["stored_rows"]), 1)
        row = self.pg_one(
            "SELECT title, tags FROM documents WHERE id = %s",
            (self.doc_id,))
        self.assertEqual(row[0], "laptop battery live guide")
        self.assertIn("laptop", list(row[1]))
        status, payload = http_json("GET", self.api + "/stats")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(
            int(payload["postgres_counts"]["documents"]), 6)


if __name__ == "__main__":
    unittest.main()
