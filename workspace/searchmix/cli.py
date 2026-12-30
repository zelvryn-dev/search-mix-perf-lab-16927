"""Command line entrypoints for local runs and container smoke checks.

Subcommands cover one seeded search, a corpus report, a health
view, the latency bench and the storage schema printout. Output is
JSON by default so container logs stay machine readable; the report
commands also accept a plain text rendering.
"""
import argparse
import json
import pathlib
import sys

from .bench_harness import bench_with_verdict
from .cache_store import RedisCacheStore
from .config import (BenchConfig, bench_config_from_env,
                     engine_config_from_env, service_config_from_env)
from .core import SearchEngine
from .corpus import generate_corpus
from .reporting import (corpus_report, format_bench_summary,
                        format_corpus_report, format_search_result,
                        health_report)
from .serialization import load_fixture_documents, load_fixture_queries
from .service import build_service, ephemeral_health_probe, pipeline_summary
from .storage import MIGRATIONS, redacted_database_url


def build_parser():
    parser = argparse.ArgumentParser(prog="searchmix")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--docs", type=int, default=200)
    parser.add_argument("--recs", type=int, default=40)
    sub = parser.add_subparsers(dest="command")
    search = sub.add_parser("search")
    search.add_argument("query", nargs="?", default="notebook battery")
    search.add_argument("--limit", type=int, default=5)
    search.add_argument("--text", action="store_true")
    sub.add_parser("corpus")
    sub.add_parser("health")
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)
    bench = sub.add_parser("bench")
    bench.add_argument("--queries", type=int, default=None)
    bench.add_argument("--text", action="store_true")
    sub.add_parser("schema")
    fixtures = sub.add_parser("fixtures")
    fixtures.add_argument("--dir", default=None)
    return parser


def _seeded_engine(args):
    bench = bench_config_from_env()
    seed = bench.seed if args.seed is None else args.seed
    docs, recs = generate_corpus(seed=seed, n_docs=args.docs,
                                 n_recs=args.recs)
    engine_config = engine_config_from_env()
    engine = SearchEngine(docs, recs,
                          cache_capacity=engine_config.cache_capacity,
                          now_day=engine_config.now_day)
    return seed, docs, recs, engine


def _fixtures_dir(args):
    if args.dir:
        return pathlib.Path(args.dir)
    return pathlib.Path(__file__).resolve().parent.parent / "fixtures"


def main(argv=None, out=None):
    out = sys.stdout if out is None else out
    args = build_parser().parse_args(argv)
    command = args.command or "search"
    if command == "schema":
        for name, statements in MIGRATIONS:
            out.write("-- migration %s\n" % name)
            for statement in statements:
                out.write(statement.strip() + ";\n")
        return 0
    if command == "fixtures":
        folder = _fixtures_dir(args)
        documents = load_fixture_documents(folder / "sample_documents.json")
        queries = load_fixture_queries(folder / "sample_queries.json")
        cards = [doc for doc in documents if doc.kind == "rec"]
        plain = [doc for doc in documents if doc.kind != "rec"]
        engine = SearchEngine(plain, cards)
        rows = []
        for query in queries:
            payload = engine.search(query, limit=5)
            rows.append({"query": query, "status": payload["status"],
                         "ids": [row["id"] for row in payload["results"]]})
        out.write(json.dumps({"documents": len(documents),
                              "queries": rows}, sort_keys=True) + "\n")
        return 0
    seed, docs, recs, engine = _seeded_engine(args)
    if command == "search":
        query = getattr(args, "query", "notebook battery")
        limit = getattr(args, "limit", 5)
        payload = engine.search(query, limit=limit)
        if getattr(args, "text", False):
            out.write(format_search_result(payload))
        else:
            service = build_service(seed=seed, n_docs=args.docs,
                                    n_recs=args.recs)
            try:
                summary = pipeline_summary(service, query, payload,
                                           limit=limit)
            finally:
                service.close()
            out.write(json.dumps(
                {"seed": seed, "status": payload["status"],
                 "normalized_terms": payload["normalized_terms"],
                 "ids": [row["id"] for row in payload["results"]],
                 "pipeline": summary},
                sort_keys=True) + "\n")
        return 0
    if command == "corpus":
        out.write(format_corpus_report(corpus_report(docs, recs)))
        return 0
    if command == "health":
        service = service_config_from_env()
        report = health_report(engine_config_from_env(), service,
                               len(docs), len(recs), engine.stats())
        report["database"] = redacted_database_url(service.database_url)
        report["redis"] = RedisCacheStore(service.redis_url).health()
        wired = build_service(seed=seed, n_docs=args.docs,
                              n_recs=args.recs)
        try:
            report["http_probe"] = ephemeral_health_probe(wired)
            _status, live = wired.health()
            report["postgres"] = live["postgres"]
            report["redis_live"] = live["redis"]
        finally:
            wired.close()
        out.write(json.dumps(report, sort_keys=True) + "\n")
        return 0
    if command == "serve":
        service = service_config_from_env()
        wired = build_service(seed=seed, n_docs=args.docs,
                              n_recs=args.recs)
        host = getattr(args, "host", None) or service.api_host
        port = getattr(args, "port", None) or service.api_port
        return wired.serve(host, port)
    if command == "bench":
        bench = bench_config_from_env()
        config = BenchConfig(
            seed=seed, n_docs=args.docs if args.docs != 200 else bench.n_docs,
            n_recs=bench.n_recs,
            n_queries=args.queries or bench.n_queries,
            p95_budget_ms=bench.p95_budget_ms,
            throughput_floor_qps=bench.throughput_floor_qps,
            memory_cap_mib=bench.memory_cap_mib)
        summary, verdict = bench_with_verdict(SearchEngine, config)
        if args.text:
            out.write(format_bench_summary(summary, verdict))
        else:
            out.write(json.dumps(summary, sort_keys=True) + "\n")
        return 0 if all(verdict.values()) else 1
    return 2
