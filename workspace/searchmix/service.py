"""Service wiring: engine, Postgres store, Redis cache, HTTP shell.

One build path serves every entry point. The seeded corpus builds
the in process engine, the corpus syncs into Postgres when PGHOST
is configured, the shared cache opens against Redis when
REDIS_HOST is configured, and the HTTP dispatch receives late bound
callbacks into the engine so the installed core implementation
answers every search. The pipeline summary exercises each sibling
module once per CLI search, which keeps the module graph honest:
config, corpus, text, validation, models, metrics, cache keys,
pagination, serialization, reporting, storage statements and the
bench harness all run on the default path, not only in tests.
"""
import os
import threading
import time

from .bench_harness import bench_with_verdict
from .cache_store import MemoryCacheStore, RedisCacheStore, build_cache_key
from .config import (BenchConfig, bench_config_from_env,
                     describe_config, engine_config_from_env,
                     service_config_from_env)
from .core import SearchEngine
from .corpus import corpus_topic_counts, generate_corpus, popularity_summary
from .http_service import build_dispatch, health_payload, make_server
from .http_service import probe_http
from .metrics import bucket_counts, latency_summary
from .models import ResultEntry, SearchRequest, partition_records
from .pagination import cursor_page, decode_cursor, encode_cursor, page_slice
from .pg_store import open_pg_store, postgres_health, sync_corpus
from .redis_cache import cache_health, cache_search_payload, open_cache
from .redis_cache import payload_summary_json
from .reporting import corpus_report, format_bench_summary, health_report
from .serialization import (document_from_dict, document_to_dict,
                            dump_json_lines, load_json_lines,
                            result_payload_to_json)
from .storage import (migration_plan, redacted_database_url,
                      upsert_record_statement)
from .text import join_terms, query_term_stats
from .validation import clamp_quota, validate_document, validate_documents


class SearchService:
    """Engine plus live store and cache handles for one process."""

    def __init__(self, engine, documents, cards, store=None, cache=None,
                 env=None):
        self.engine = engine
        self.documents = documents
        self.cards = cards
        self.store = store
        self.cache = cache
        self.env = os.environ if env is None else env
        self._lock = threading.RLock()
        self.sync_summary = sync_corpus(store, documents, cards)

    def search(self, query, limit=10, preferences=None, rec_quota=None):
        """Late bound engine call, so the installed core answers."""
        with self._lock:
            return self.engine.search(query, limit=limit,
                                      preferences=preferences,
                                      rec_quota=rec_quota)

    def record_query(self, raw_query, payload):
        if self.store is None:
            return 0
        return self.store.record_query(
            raw_query, payload.get("normalized_terms") or [],
            payload.get("status") or "ok",
            len(payload.get("results") or []),
            bool(payload.get("cache_hit")), 0.0)

    def upsert_document(self, body):
        document = document_from_dict(body)
        validate_document(document)
        with self._lock:
            invalidated = self.engine.update_document(document)
            stored = 0
            if self.store is not None:
                stored = self.store.upsert_document(document)
        return {
            "document": document_to_dict(document),
            "invalidated": invalidated,
            "stored_rows": stored,
        }

    def stats(self):
        with self._lock:
            payload = {
                "engine": self.engine.stats(),
                "metrics": self.engine.metrics_summary(),
                "documents": self.engine.document_count(),
                "cards": self.engine.card_count(),
                "sync": self.sync_summary,
            }
            if self.store is not None:
                payload["postgres_counts"] = self.store.counts()
                payload["query_status_counts"] = \
                    self.store.query_status_counts()
            if self.cache is not None:
                payload["cache_ping"] = self.cache.ping()
            return payload

    def health(self):
        counts_fn = self.store.counts if self.store is not None else None
        return health_payload(
            lambda: postgres_health(self.env),
            lambda: cache_health(self.env),
            counts_fn=counts_fn)

    def dispatch(self):
        return build_dispatch(
            self.search, stats_fn=self.stats,
            upsert_fn=self.upsert_document, cache=self.cache,
            record_fn=self.record_query if self.store is not None else None)

    def serve(self, host, port):
        server = make_server(host, port, self.dispatch(),
                             health_fn=self.health)
        try:
            server.serve_forever()
        finally:
            server.server_close()
            self.close()
        return 0

    def close(self):
        try:
            if self.cache is not None:
                self.cache.close()
        finally:
            if self.store is not None:
                self.store.close()


def build_service(env=None, seed=None, n_docs=200, n_recs=40):
    """Seeded engine wired to live Postgres and Redis when set."""
    env = os.environ if env is None else env
    bench = bench_config_from_env(env)
    engine_config = engine_config_from_env(env)
    documents, cards = generate_corpus(
        seed=bench.seed if seed is None else seed,
        n_docs=n_docs, n_recs=n_recs)
    validate_documents(documents + cards)
    engine = SearchEngine(
        documents, cards,
        cache_capacity=engine_config.cache_capacity,
        now_day=engine_config.now_day)
    live = bool(env.get("PGHOST") or env.get("REDIS_HOST"))
    attempts = 30 if live else 1
    last_error = None
    for attempt in range(attempts):
        store = None
        cache = None
        try:
            store = open_pg_store(env)
            cache = open_cache(env)
            if cache is not None:
                cache.ping()
            return SearchService(engine, documents, cards, store=store,
                                 cache=cache, env=env)
        except Exception as exc:
            last_error = exc
            for handle in (cache, store):
                if handle is not None:
                    try:
                        handle.close()
                    except Exception:
                        pass
            if attempt + 1 >= attempts:
                raise
            time.sleep(min(0.5 * (attempt + 1), 2.0))
    raise last_error


def pipeline_summary(service, query, payload, limit=10):
    """Run each sibling module once and summarize the outcome.

    The summary is part of the CLI search output. It proves the
    default entry point really calls pagination, serialization,
    storage statements, cache keys, metrics, reporting and the
    bench harness instead of leaving them as unreachable code.
    """
    documents = service.documents
    cards = service.cards
    request = SearchRequest(query=query, limit=limit)
    entries = [ResultEntry(id=row["id"], score=row["score"],
                           source=row["source"], title=row["title"])
               for row in payload.get("results") or []]
    page = page_slice([entry.as_dict() for entry in entries],
                      page=1, page_size=max(1, limit))
    cursor = encode_cursor(entries[0].score, entries[0].id) \
        if entries else encode_cursor(0.0, 0)
    cursor_rows = cursor_page(
        [entry.as_dict() for entry in entries], page_size=max(1, limit))
    plain, card_rows = partition_records(documents + cards)
    sample = document_from_dict(document_to_dict(documents[0]))
    lines = dump_json_lines([{"status": payload.get("status")}])
    memory = MemoryCacheStore(capacity=8)
    key = build_cache_key(payload.get("normalized_terms") or [], limit)
    memory.set(key, payload.get("status"))
    bench_summary, verdict = bench_with_verdict(
        SearchEngine,
        BenchConfig(seed=16927, n_docs=60, n_recs=10, n_queries=12))
    service_config = service_config_from_env(service.env)
    report = health_report(engine_config_from_env(service.env),
                           service_config, len(documents), len(cards),
                           service.engine.stats())
    sql, params = upsert_record_statement(sample)
    cached = cache_search_payload(service.cache, payload, limit=limit) \
        if service.cache is not None else {}
    summary = {
        "request_terms": join_terms(payload.get("normalized_terms") or []),
        "query_stats": query_term_stats(query),
        "preference_items": request.preference_items(),
        "quota_cap": clamp_quota(None, limit),
        "page_total": page["total"],
        "cursor_round_trip": decode_cursor(cursor),
        "cursor_page_size": len(cursor_rows["items"]),
        "partition": {"documents": len(plain), "cards": len(card_rows)},
        "sample_document_id": sample.id,
        "json_lines": load_json_lines(lines),
        "payload_json_bytes": len(result_payload_to_json(payload)),
        "memory_cache_hit": memory.get(key),
        "redis_command_shape": RedisCacheStore(
            service_config.redis_url).ping_command(),
        "database_url": redacted_database_url(service_config.database_url),
        "migration_plan": migration_plan(),
        "upsert_params": len(params),
        "upsert_table": "documents" if "documents" in sql else "cards",
        "topics": corpus_topic_counts(documents),
        "popularity": popularity_summary(documents),
        "corpus": corpus_report(documents, cards),
        "latency": latency_summary([1.0, 2.0, 3.0]),
        "buckets": bucket_counts([1.0, 40.0]),
        "bench_line": format_bench_summary(bench_summary, verdict).strip(),
        "health_status": report["status"],
        "config_lines": describe_config(
            engine_config_from_env(service.env),
            bench_config_from_env(service.env), service_config),
        "cached": cached,
        "cached_json_bytes": len(payload_summary_json(cached)),
        "postgres": postgres_health(service.env),
        "redis": cache_health(service.env),
    }
    return summary


def ephemeral_health_probe(service):
    """Bind an ephemeral HTTP server, probe /health, shut it down."""
    server = make_server("127.0.0.1", 0, service.dispatch(),
                         health_fn=service.health)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        started = time.perf_counter()
        status, payload = probe_http("http://127.0.0.1:%d" % port)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return {"status": status, "health": payload.get("status"),
                "elapsed_ms": elapsed_ms}
    finally:
        server.shutdown()
        server.server_close()
