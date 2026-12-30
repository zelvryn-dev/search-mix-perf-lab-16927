"""Cache key construction and store adapters for result payloads.

Redis holds shared result payloads in the compose deployment
through the redis.Redis client in searchmix.redis_cache, while
each process keeps a small in memory store for local tooling and
tests. Both sides share one key format so an entry written by one
process reads back identically in another.
"""
import hashlib
import json
import time
from urllib.parse import urlsplit

KEY_PREFIX = "searchmix:v2"
DEFAULT_TTL_SECONDS = 300


def build_cache_key(terms, limit, preferences=None, rec_quota=None):
    """Stable key text for one normalized query shape."""
    preference_part = ",".join(
        "%s=%r" % (tag, weight)
        for tag, weight in sorted((preferences or {}).items()))
    quota_part = "default" if rec_quota is None else str(rec_quota)
    return "%s:q=%s:limit=%d:prefs=%s:quota=%s" % (
        KEY_PREFIX, "+".join(terms), int(limit), preference_part,
        quota_part)


def hashed_cache_key(terms, limit, preferences=None, rec_quota=None):
    """Fixed length digest form of the cache key for Redis storage."""
    raw = build_cache_key(terms, limit, preferences, rec_quota)
    return KEY_PREFIX + ":" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def encode_payload(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def decode_payload(text):
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    return json.loads(text)


def parse_redis_url(url):
    parts = urlsplit(url)
    if parts.scheme not in ("redis", "rediss"):
        raise ValueError("redis url scheme must be redis or rediss")
    database = parts.path.lstrip("/")
    return {
        "scheme": parts.scheme,
        "host": parts.hostname or "localhost",
        "port": parts.port or 6379,
        "database": int(database) if database else 0,
        "tls": parts.scheme == "rediss",
    }


class MemoryCacheStore:
    """Process local payload store with per entry expiry."""

    def __init__(self, capacity=1024, ttl_seconds=DEFAULT_TTL_SECONDS,
                 clock=time.monotonic):
        if capacity < 0:
            raise ValueError("capacity must be non negative")
        self.capacity = capacity
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._entries = {}
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def get(self, key):
        entry = self._entries.get(key)
        if entry is None:
            self._misses += 1
            return None
        expires_at, payload = entry
        if expires_at <= self._clock():
            del self._entries[key]
            self._misses += 1
            return None
        self._hits += 1
        return payload

    def set(self, key, payload, ttl_seconds=None):
        if self.capacity == 0:
            return False
        ttl = self.ttl_seconds if ttl_seconds is None else ttl_seconds
        if key not in self._entries and len(self._entries) >= self.capacity:
            oldest = next(iter(self._entries))
            del self._entries[oldest]
            self._evictions += 1
        self._entries[key] = (self._clock() + ttl, payload)
        return True

    def delete(self, key):
        return self._entries.pop(key, None) is not None

    def clear(self):
        removed = len(self._entries)
        self._entries.clear()
        return removed

    def keys(self):
        return sorted(self._entries)

    def stats(self):
        return {
            "hits": self._hits,
            "misses": self._misses,
            "evictions": self._evictions,
            "size": len(self._entries),
            "capacity": self.capacity,
        }


class RedisCacheStore:
    """Key and command shape for the Redis backed payload store.

    The live client lives in searchmix.redis_cache and executes
    these commands through redis.Redis over TCP when REDIS_HOST is
    configured. This class pins the wire format in one reviewed
    place so key construction stays identical across processes.
    """

    def __init__(self, url="redis://cache:6379/0",
                 ttl_seconds=DEFAULT_TTL_SECONDS):
        self.connection = parse_redis_url(url)
        self.ttl_seconds = ttl_seconds

    def get_command(self, key):
        return ("GET", key)

    def set_command(self, key, payload, ttl_seconds=None):
        ttl = self.ttl_seconds if ttl_seconds is None else ttl_seconds
        return ("SET", key, encode_payload(payload), "EX", str(int(ttl)))

    def delete_command(self, key):
        return ("DEL", key)

    def ping_command(self):
        return ("PING",)

    def health(self):
        return {
            "host": self.connection["host"],
            "port": self.connection["port"],
            "database": self.connection["database"],
            "tls": self.connection["tls"],
            "ttl_seconds": self.ttl_seconds,
        }
