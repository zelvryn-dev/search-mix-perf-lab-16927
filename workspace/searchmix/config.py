"""Runtime configuration for search serving and offline tooling.

Configuration values come from constructor arguments in tests and
from SEARCHMIX_ prefixed environment variables in deployed
containers. Every value is validated at load time so a bad deploy
fails during startup rather than during the first query.
"""
import os
from dataclasses import dataclass

DEFAULT_CACHE_CAPACITY = 128
DEFAULT_NOW_DAY = 100
DEFAULT_LIMIT = 10
MAX_LIMIT = 100
DEFAULT_SEED = 16927
DEFAULT_DOC_COUNT = 800
DEFAULT_REC_COUNT = 120
DEFAULT_QUERY_COUNT = 400


@dataclass(frozen=True)
class EngineConfig:
    """Serving knobs for one SearchEngine instance."""

    cache_capacity: int = DEFAULT_CACHE_CAPACITY
    now_day: int = DEFAULT_NOW_DAY
    default_limit: int = DEFAULT_LIMIT
    max_limit: int = MAX_LIMIT

    def validate(self):
        if self.cache_capacity < 0:
            raise ValueError("cache_capacity must be non negative")
        if self.now_day < 0:
            raise ValueError("now_day must be non negative")
        if not 1 <= self.default_limit <= self.max_limit:
            raise ValueError("default_limit must sit within max_limit")
        return self


@dataclass(frozen=True)
class BenchConfig:
    """Seeded corpus shape and latency budget for the bench harness."""

    seed: int = DEFAULT_SEED
    n_docs: int = DEFAULT_DOC_COUNT
    n_recs: int = DEFAULT_REC_COUNT
    n_queries: int = DEFAULT_QUERY_COUNT
    p95_budget_ms: float = 35.0
    throughput_floor_qps: float = 400.0
    memory_cap_mib: float = 256.0

    def validate(self):
        if self.n_docs <= 0 or self.n_queries <= 0:
            raise ValueError("bench corpus and query counts must be positive")
        if self.n_recs < 0:
            raise ValueError("bench card count must be non negative")
        if self.p95_budget_ms <= 0 or self.memory_cap_mib <= 0:
            raise ValueError("bench budgets must be positive")
        return self


@dataclass(frozen=True)
class ServiceConfig:
    """Connection settings for the backing stores in compose."""

    database_url: str = "postgres://searchmix:searchmix@db:5432/searchmix"
    redis_url: str = "redis://cache:6379/0"
    cache_ttl_seconds: int = 300
    statement_timeout_ms: int = 2000

    def validate(self):
        if not self.database_url.startswith(("postgres://", "postgresql://")):
            raise ValueError("database_url must use the postgres scheme")
        if not self.redis_url.startswith(("redis://", "rediss://")):
            raise ValueError("redis_url must use the redis scheme")
        if self.cache_ttl_seconds <= 0:
            raise ValueError("cache_ttl_seconds must be positive")
        if self.statement_timeout_ms <= 0:
            raise ValueError("statement_timeout_ms must be positive")
        return self


def _env_int(env, name, fallback):
    raw = env.get(name)
    if raw is None or raw == "":
        return fallback
    try:
        return int(raw)
    except ValueError:
        raise ValueError("%s must be an integer, got %r" % (name, raw))


def engine_config_from_env(env=None):
    env = os.environ if env is None else env
    return EngineConfig(
        cache_capacity=_env_int(env, "SEARCHMIX_CACHE_CAPACITY",
                                DEFAULT_CACHE_CAPACITY),
        now_day=_env_int(env, "SEARCHMIX_NOW_DAY", DEFAULT_NOW_DAY),
        default_limit=_env_int(env, "SEARCHMIX_DEFAULT_LIMIT",
                               DEFAULT_LIMIT),
    ).validate()


def bench_config_from_env(env=None):
    env = os.environ if env is None else env
    return BenchConfig(
        seed=_env_int(env, "SEARCHMIX_SEED", DEFAULT_SEED),
        n_docs=_env_int(env, "SEARCHMIX_DOCS", DEFAULT_DOC_COUNT),
        n_recs=_env_int(env, "SEARCHMIX_RECS", DEFAULT_REC_COUNT),
        n_queries=_env_int(env, "SEARCHMIX_QUERIES", DEFAULT_QUERY_COUNT),
    ).validate()


def service_config_from_env(env=None):
    env = os.environ if env is None else env
    return ServiceConfig(
        database_url=env.get("DATABASE_URL", ServiceConfig.database_url),
        redis_url=env.get("REDIS_URL", ServiceConfig.redis_url),
        cache_ttl_seconds=_env_int(env, "SEARCHMIX_CACHE_TTL", 300),
        statement_timeout_ms=_env_int(env, "SEARCHMIX_STMT_TIMEOUT_MS", 2000),
    ).validate()


def describe_config(engine, bench, service):
    """Render one line per config group for startup logs."""
    return [
        "engine cache_capacity=%d now_day=%d default_limit=%d"
        % (engine.cache_capacity, engine.now_day, engine.default_limit),
        "bench seed=%d docs=%d recs=%d queries=%d p95_budget_ms=%.1f"
        % (bench.seed, bench.n_docs, bench.n_recs, bench.n_queries,
           bench.p95_budget_ms),
        "service cache_ttl_seconds=%d statement_timeout_ms=%d"
        % (service.cache_ttl_seconds, service.statement_timeout_ms),
    ]
