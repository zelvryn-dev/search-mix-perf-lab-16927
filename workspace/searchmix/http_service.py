"""Real TCP HTTP service built on ThreadingHTTPServer.

The search engine stays a pure in process object in searchmix.core.
This module is the socket shell: it binds a TCP port, parses JSON
bodies, strips query strings and hands each request to injected
callbacks. Injection is the key contract. The service entry point
passes a late bound search callback, so whichever implementation of
the public API is installed in core answers POST /search, and the
health callback probes the real database and cache on every
request. Handler threads are daemonic and the server socket is
closed in a finally block by the caller.
"""
import json
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .redis_cache import cache_search_payload


def build_dispatch(search_fn, stats_fn=None, upsert_fn=None,
                   cache=None, record_fn=None):
    """Dispatch closure over search, stats and document upsert.

    A served search writes its mixed payload to the shared cache
    exactly once and records one query log row through record_fn
    when the caller wired a live store. Both side effects report
    back in the response so callers can verify the writes landed.
    """

    def dispatch(method, path, body):
        method = str(method).upper()
        body = dict(body or {})
        if method == "POST" and path == "/search":
            query = str(body.get("query") or "")
            limit = int(body.get("limit") or 10)
            preferences = body.get("preferences") or None
            rec_quota = body.get("rec_quota")
            payload = search_fn(query, limit=limit,
                                preferences=preferences,
                                rec_quota=rec_quota)
            response = dict(payload)
            if cache is not None:
                response["cached"] = cache_search_payload(
                    cache, payload, limit=limit,
                    preferences=preferences, rec_quota=rec_quota)
            if record_fn is not None:
                response["query_log_id"] = record_fn(query, payload)
            return 200, response
        if method == "POST" and path == "/documents":
            if upsert_fn is None:
                return 501, {"error": "upsert callback not configured"}
            return 201, upsert_fn(body)
        if method == "GET" and path == "/stats":
            if stats_fn is None:
                return 501, {"error": "stats callback not configured"}
            return 200, stats_fn()
        return 404, {"error": "unknown route", "path": path}

    return dispatch


def make_handler(dispatch, health_fn=None):
    """BaseHTTPRequestHandler subclass bound to injected callbacks."""

    class ServiceHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _send(self, status, payload):
            data = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _dispatch(self, method):
            path = self.path.split("?", 1)[0]
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            try:
                body = json.loads(raw.decode("utf-8")) if raw else {}
            except ValueError:
                self._send(400, {"error": "invalid json body"})
                return
            try:
                if method == "GET" and path == "/health" \
                        and health_fn is not None:
                    status, payload = health_fn()
                else:
                    status, payload = dispatch(method, path, body)
            except Exception as exc:
                status, payload = 500, {"error": type(exc).__name__}
            self._send(status, payload)

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def log_message(self, format, *args):
            pass

    return ServiceHandler


def make_server(host, port, dispatch, health_fn=None):
    """Bind a ThreadingHTTPServer. Port 0 picks an ephemeral port."""
    server = ThreadingHTTPServer((host, int(port)),
                                 make_handler(dispatch, health_fn))
    server.daemon_threads = True
    return server


def health_payload(pg_probe, cache_probe, counts_fn=None):
    """Compose the /health body from live dependency probes."""
    pg = pg_probe()
    cache = cache_probe()
    ok = (not pg["configured"] or pg["ok"]) and \
        (not cache["configured"] or cache["ok"])
    payload = {
        "status": "ok" if ok else "degraded",
        "postgres": pg,
        "redis": cache,
    }
    if counts_fn is not None:
        payload["counts"] = counts_fn()
    return (200 if ok else 503), payload


def probe_http(base_url, path="/health", body=None, timeout=5):
    """One real HTTP round trip through urllib, returning the reply."""
    url = str(base_url).rstrip("/") + path
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        url, data=data, headers=headers,
        method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(
                response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))
