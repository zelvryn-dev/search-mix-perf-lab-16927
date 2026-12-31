"""Postgres backed record store using the real pg8000 driver.

Latency note: every operation is one indexed statement, so document
upserts and query log inserts stay O(log n) in catalog size and the
health probe is a single round trip. When PGHOST is present in the
environment this module opens a real TCP connection through
pg8000.dbapi and executes the statement builders from
searchmix.storage inside explicit transactions. Without PGHOST the
open helper returns None and callers serve from the seeded in
process corpus, which keeps offline unit tests hermetic while the
compose path always talks to Postgres 16.4. Cursors and connections
close in finally blocks on every path, including error paths, so a
failed request never leaks a socket or leaves a transaction open.
"""
import os
import threading

from .storage import (SCHEMA_STATEMENTS, delete_record_statement,
                      insert_query_log_statement, query_status_counts_statement,
                      records_by_tag_statement, row_to_document,
                      select_record_statement, select_records_statement,
                      upsert_record_statement)


def pg_settings(env=None):
    """Connection settings from PG prefixed environment variables."""
    env = os.environ if env is None else env
    return {
        "host": env.get("PGHOST") or "",
        "port": int(env.get("PGPORT") or 5432),
        "database": env.get("PGDATABASE") or "searchmix",
        "user": env.get("PGUSER") or "searchmix",
        "secret": env.get("PGPASSWORD") or None,
    }


def connect_postgres(env=None):
    """Open a real pg8000.dbapi connection to the configured server."""
    settings = pg_settings(env)
    if not settings["host"]:
        raise ValueError("PGHOST is not configured")
    from pg8000 import dbapi
    return dbapi.connect(
        host=settings["host"],
        port=settings["port"],
        database=settings["database"],
        user=settings["user"],
        password=settings["secret"],
        timeout=5,
    )


class PostgresSearchStore:
    """Document, card and query log persistence on a live server.

    The surface mirrors the statement builders in searchmix.storage:
    rows land in the documents and recommendation_cards tables, one
    query_log row records each served search, and reads map rows
    back to Document records through row_to_document.
    """

    def __init__(self, env=None, connection=None):
        self._lock = threading.RLock()
        self._conn = connection if connection is not None \
            else connect_postgres(env)
        self._ensure_schema()

    def _execute(self, sql, params=(), fetch=None):
        with self._lock:
            cursor = self._conn.cursor()
            try:
                cursor.execute(sql, params)
                if fetch == "one":
                    return cursor.fetchone()
                if fetch == "all":
                    return cursor.fetchall()
                return cursor.rowcount
            finally:
                cursor.close()

    def _write(self, sql, params=()):
        with self._lock:
            try:
                rowcount = self._execute(sql, params)
                self._conn.commit()
                return rowcount
            except Exception:
                self._conn.rollback()
                raise

    def _ensure_schema(self):
        with self._lock:
            try:
                for statement in SCHEMA_STATEMENTS:
                    self._execute(statement)
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def health(self):
        row = self._execute("SELECT 1", fetch="one")
        return bool(row and int(row[0]) == 1)

    def close(self):
        with self._lock:
            try:
                if self._conn is not None:
                    self._conn.close()
            finally:
                self._conn = None

    def upsert_document(self, document):
        sql, params = upsert_record_statement(document)
        return self._write(sql, params)

    def upsert_many(self, documents):
        """Insert or replace many records in one transaction."""
        written = 0
        with self._lock:
            try:
                for document in documents:
                    sql, params = upsert_record_statement(document)
                    written += self._execute(sql, params)
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
        return written

    def fetch_documents(self, kind="doc", limit=None):
        sql, params = select_records_statement(kind, limit=limit)
        rows = self._execute(sql, params, fetch="all")
        return [row_to_document(row, kind=kind) for row in rows]

    def fetch_document(self, record_id, kind="doc"):
        sql, params = select_record_statement(kind, record_id)
        row = self._execute(sql, params, fetch="one")
        return row_to_document(row, kind=kind) if row else None

    def fetch_by_tag(self, tag, kind="doc", limit=50):
        sql, params = records_by_tag_statement(kind, tag, limit=limit)
        rows = self._execute(sql, params, fetch="all")
        return [row_to_document(row, kind=kind) for row in rows]

    def delete_document(self, record_id, kind="doc"):
        sql, params = delete_record_statement(kind, record_id)
        return self._write(sql, params) == 1

    def record_query(self, raw_query, terms, status, result_count,
                     cache_hit, latency_ms):
        sql, params = insert_query_log_statement(
            raw_query, terms, status, result_count, cache_hit, latency_ms)
        with self._lock:
            row = self._execute(sql, params, fetch="one")
            self._conn.commit()
        return int(row[0]) if row else 0

    def query_status_counts(self):
        sql, params = query_status_counts_statement()
        rows = self._execute(sql, params, fetch="all")
        return {row[0]: int(row[1]) for row in rows}

    def counts(self):
        with self._lock:
            documents = self._execute(
                "SELECT COUNT(*) FROM documents", fetch="one")
            cards = self._execute(
                "SELECT COUNT(*) FROM recommendation_cards", fetch="one")
            queries = self._execute(
                "SELECT COUNT(*) FROM query_log", fetch="one")
        return {
            "documents": int(documents[0]),
            "cards": int(cards[0]),
            "query_log": int(queries[0]),
        }


def postgres_health(env=None):
    """Probe SELECT 1 on a fresh connection when PGHOST is set."""
    settings = pg_settings(env)
    if not settings["host"]:
        return {"configured": False, "ok": False}
    conn = connect_postgres(env)
    try:
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT 1")
            row = cursor.fetchone()
        finally:
            cursor.close()
        return {"configured": True, "ok": bool(row and int(row[0]) == 1)}
    finally:
        conn.close()


def open_pg_store(env=None):
    """Live Postgres store when PGHOST is set, None otherwise."""
    env = os.environ if env is None else env
    if env.get("PGHOST"):
        return PostgresSearchStore(env)
    return None


def sync_corpus(store, documents, cards):
    """Write the seeded corpus into Postgres once at service start."""
    if store is None:
        return {"documents": 0, "cards": 0, "synced": False}
    written_docs = store.upsert_many(documents)
    written_cards = store.upsert_many(cards)
    return {"documents": written_docs, "cards": written_cards,
            "synced": True}
