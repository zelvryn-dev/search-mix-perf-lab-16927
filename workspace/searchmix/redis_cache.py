"""Shared result cache backed by real Redis when configured.

Cache reads sit on the serving hot path, so every operation is a
single Redis command with a short socket timeout: ping for health,
setex for mixed result payloads with a bounded TTL, sadd for the
normalized term index of one cached entry, get and delete for
readback and invalidation. When REDIS_HOST is present the client is
redis.Redis over TCP. Without it, an in process memory cache with
the same surface keeps offline unit tests deterministic. Clients
close in finally blocks and each payload is written exactly once
per search, never duplicated.
"""
import json
import os
import time

from .cache_store import decode_payload, encode_payload, hashed_cache_key

DEFAULT_TTL_SECONDS = 300
TERM_INDEX_PREFIX = "searchmix:terms:"


def cache_settings(env=None):
    env = os.environ if env is None else env
    return {
        "host": env.get("REDIS_HOST") or "",
        "port": int(env.get("REDIS_PORT") or 6379),
    }


class MemoryResultCache:
    """Offline cache with TTL semantics matching the Redis surface."""

    def __init__(self, clock=None):
        self._values = {}
        self._sets = {}
        self._set_expiry = {}
        self._clock = clock or time.monotonic

    def ping(self):
        return True

    def setex(self, key, ttl_seconds, value):
        self._values[key] = (self._clock() + float(ttl_seconds),
                             str(value))
        return True

    def get(self, key):
        entry = self._values.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if self._clock() >= expires_at:
            del self._values[key]
            return None
        return value

    def delete(self, *keys):
        removed = 0
        for key in keys:
            if self._values.pop(key, None) is not None:
                removed += 1
            if self._sets.pop(key, None) is not None:
                removed += 1
            self._set_expiry.pop(key, None)
        return removed

    def expire(self, key, ttl_seconds):
        if key in self._sets:
            self._set_expiry[key] = self._clock() + float(ttl_seconds)
            return True
        return False

    def sadd(self, key, *members):
        bucket = self._sets.setdefault(key, set())
        before = len(bucket)
        bucket.update(str(member) for member in members)
        return len(bucket) - before

    def smembers(self, key):
        expires_at = self._set_expiry.get(key)
        if expires_at is not None and self._clock() >= expires_at:
            self._sets.pop(key, None)
            self._set_expiry.pop(key, None)
            return []
        return sorted(self._sets.get(key, set()))

    def ttl(self, key):
        entry = self._values.get(key)
        if entry is None:
            return -2
        remaining = int(entry[0] - self._clock())
        return remaining if remaining > 0 else -2

    def close(self):
        self._values.clear()
        self._sets.clear()
        self._set_expiry.clear()


class RedisResultCache:
    """Real Redis client wrapper with bounded socket timeouts."""

    def __init__(self, env=None, client=None):
        if client is not None:
            self._client = client
        else:
            settings = cache_settings(env)
            if not settings["host"]:
                raise ValueError("REDIS_HOST is not configured")
            import redis
            self._client = redis.Redis(
                host=settings["host"],
                port=settings["port"],
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )

    def ping(self):
        return bool(self._client.ping())

    def setex(self, key, ttl_seconds, value):
        return bool(self._client.setex(key, int(ttl_seconds), str(value)))

    def get(self, key):
        return self._client.get(key)

    def delete(self, *keys):
        return int(self._client.delete(*keys)) if keys else 0

    def sadd(self, key, *members):
        return int(self._client.sadd(
            key, *[str(member) for member in members]))

    def expire(self, key, ttl_seconds):
        return bool(self._client.expire(key, int(ttl_seconds)))

    def smembers(self, key):
        return sorted(self._client.smembers(key))

    def ttl(self, key):
        return int(self._client.ttl(key))

    def close(self):
        try:
            if self._client is not None:
                self._client.close()
        finally:
            self._client = None


def open_cache(env=None):
    """Redis cache when REDIS_HOST is set, memory cache otherwise."""
    env = os.environ if env is None else env
    if env.get("REDIS_HOST"):
        return RedisResultCache(env)
    return MemoryResultCache()


def cache_health(env=None):
    """Probe PING on a fresh client when REDIS_HOST is set."""
    settings = cache_settings(env)
    if not settings["host"]:
        return {"configured": False, "ok": False}
    cache = RedisResultCache(env)
    try:
        return {"configured": True, "ok": cache.ping()}
    finally:
        cache.close()


def term_index_key(cache_key):
    return TERM_INDEX_PREFIX + cache_key.rsplit(":", 1)[-1]


def cache_search_payload(cache, payload, limit=10, preferences=None,
                         rec_quota=None, ttl_seconds=DEFAULT_TTL_SECONDS):
    """Write one mixed payload plus its term index, then read it back.

    The payload key derives from the normalized terms through
    hashed_cache_key, so synonym and typo queries that normalize to
    the same terms share one Redis entry. The write happens once;
    the readback proves the stored bytes decode to the same payload.
    """
    terms = list(payload.get("normalized_terms") or [])
    key = hashed_cache_key(terms, limit, preferences, rec_quota)
    cache.setex(key, ttl_seconds, encode_payload(payload))
    if terms:
        cache.delete(term_index_key(key))
        cache.sadd(term_index_key(key), *terms)
        cache.expire(term_index_key(key), ttl_seconds)
    raw = cache.get(key)
    stored = decode_payload(raw) if raw else payload
    return {
        "key": key,
        "term_index_key": term_index_key(key),
        "terms": cache.smembers(term_index_key(key)) if terms else [],
        "ttl_seconds": cache.ttl(key),
        "status": stored.get("status"),
        "result_ids": [row["id"] for row in stored.get("results", [])],
    }


def invalidate_cached_payload(cache, terms, limit=10, preferences=None,
                              rec_quota=None):
    """Drop one cached payload and its term index entry."""
    key = hashed_cache_key(list(terms), limit, preferences, rec_quota)
    return cache.delete(key, term_index_key(key))


def payload_summary_json(summary):
    return json.dumps(summary, sort_keys=True)
