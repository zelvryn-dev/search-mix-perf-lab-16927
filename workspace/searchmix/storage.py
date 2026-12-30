"""Postgres storage layer: schema, statements and row mapping.

The serving process reads documents and cards from Postgres in the
compose deployment and writes one query log row per search. This
module owns every SQL string plus the mapping between table rows
and Document records. Statement builders return the SQL text and a
parameter tuple so callers hand both to their driver unchanged;
values never get interpolated into SQL text.
"""
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .models import Document

DOCUMENTS_TABLE = "documents"
CARDS_TABLE = "recommendation_cards"
QUERY_LOG_TABLE = "query_log"
CACHE_ENTRIES_TABLE = "cache_entries"

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS documents (
        id BIGINT PRIMARY KEY,
        title TEXT NOT NULL,
        body TEXT NOT NULL DEFAULT '',
        tags TEXT[] NOT NULL DEFAULT '{}',
        updated_day INTEGER NOT NULL DEFAULT 0,
        popularity DOUBLE PRECISION NOT NULL DEFAULT 0,
        feature_version INTEGER NOT NULL DEFAULT 3,
        schema_version INTEGER NOT NULL DEFAULT 2,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS recommendation_cards (
        id BIGINT PRIMARY KEY,
        title TEXT NOT NULL,
        body TEXT NOT NULL DEFAULT '',
        tags TEXT[] NOT NULL DEFAULT '{}',
        updated_day INTEGER NOT NULL DEFAULT 0,
        popularity DOUBLE PRECISION NOT NULL DEFAULT 0,
        feature_version INTEGER NOT NULL DEFAULT 3,
        schema_version INTEGER NOT NULL DEFAULT 2,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS query_log (
        id BIGSERIAL PRIMARY KEY,
        raw_query TEXT NOT NULL,
        normalized_terms TEXT[] NOT NULL DEFAULT '{}',
        status TEXT NOT NULL,
        result_count INTEGER NOT NULL DEFAULT 0,
        cache_hit BOOLEAN NOT NULL DEFAULT FALSE,
        latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS cache_entries (
        cache_key TEXT PRIMARY KEY,
        normalized_terms TEXT[] NOT NULL DEFAULT '{}',
        payload JSONB NOT NULL,
        expires_at TIMESTAMPTZ NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS documents_tags_idx "
    "ON documents USING GIN (tags)",
    "CREATE INDEX IF NOT EXISTS cards_tags_idx "
    "ON recommendation_cards USING GIN (tags)",
    "CREATE INDEX IF NOT EXISTS query_log_created_idx "
    "ON query_log (created_at DESC)",
    "CREATE INDEX IF NOT EXISTS cache_entries_expiry_idx "
    "ON cache_entries (expires_at)",
)

MIGRATIONS = (
    ("001_schema", SCHEMA_STATEMENTS),
)

_RECORD_COLUMNS = (
    "id", "title", "body", "tags", "updated_day", "popularity",
    "feature_version",
)


def table_for_kind(kind):
    return CARDS_TABLE if kind == "rec" else DOCUMENTS_TABLE


def upsert_record_statement(document):
    """Insert or replace one document or card row by primary key."""
    table = table_for_kind(document.kind)
    columns = ", ".join(_RECORD_COLUMNS)
    markers = ", ".join(["%s"] * len(_RECORD_COLUMNS))
    updates = ", ".join(
        "%s = EXCLUDED.%s" % (column, column)
        for column in _RECORD_COLUMNS[1:])
    sql = (
        "INSERT INTO %s (%s) VALUES (%s) "
        "ON CONFLICT (id) DO UPDATE SET %s, updated_at = now()"
        % (table, columns, markers, updates))
    params = (
        document.id, document.title, document.body, list(document.tags),
        document.updated_day, document.popularity, document.feature_version)
    return sql, params


def select_records_statement(kind, limit=None, after_id=None):
    """Page through one record table in id order."""
    table = table_for_kind(kind)
    columns = ", ".join(_RECORD_COLUMNS)
    sql = "SELECT %s FROM %s" % (columns, table)
    params = []
    if after_id is not None:
        sql += " WHERE id > %s"
        params.append(after_id)
    sql += " ORDER BY id ASC"
    if limit is not None:
        sql += " LIMIT %s"
        params.append(int(limit))
    return sql, tuple(params)


def select_record_statement(kind, record_id):
    table = table_for_kind(kind)
    columns = ", ".join(_RECORD_COLUMNS)
    return ("SELECT %s FROM %s WHERE id = %%s" % (columns, table),
            (int(record_id),))


def delete_record_statement(kind, record_id):
    table = table_for_kind(kind)
    return "DELETE FROM %s WHERE id = %%s" % table, (int(record_id),)


def records_by_tag_statement(kind, tag, limit=50):
    table = table_for_kind(kind)
    columns = ", ".join(_RECORD_COLUMNS)
    sql = ("SELECT %s FROM %s WHERE tags @> ARRAY[%%s]::text[] "
           "ORDER BY popularity DESC, id ASC LIMIT %%s" % (columns, table))
    return sql, (tag, int(limit))


def insert_query_log_statement(raw_query, terms, status, result_count,
                               cache_hit, latency_ms):
    sql = (
        "INSERT INTO query_log (raw_query, normalized_terms, status, "
        "result_count, cache_hit, latency_ms) "
        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id")
    params = (raw_query, list(terms), status, int(result_count),
              bool(cache_hit), float(latency_ms))
    return sql, params


def recent_query_log_statement(limit=20):
    sql = ("SELECT id, raw_query, normalized_terms, status, result_count, "
           "cache_hit, latency_ms, created_at FROM query_log "
           "ORDER BY created_at DESC, id DESC LIMIT %s")
    return sql, (int(limit),)


def query_status_counts_statement():
    return ("SELECT status, count(*) FROM query_log "
            "GROUP BY status ORDER BY status ASC", ())


def prune_cache_entries_statement():
    return "DELETE FROM cache_entries WHERE expires_at <= now()", ()


def row_to_document(row, kind="doc"):
    """Map one selected row (mapping or sequence) to a Document."""
    if isinstance(row, dict):
        values = [row[column] for column in _RECORD_COLUMNS]
    else:
        values = list(row)
    record_id, title, body, tags, updated_day, popularity, version = values
    return Document(
        id=int(record_id), title=title, body=body or "",
        tags=tuple(tags or ()), updated_day=int(updated_day),
        popularity=float(popularity), feature_version=int(version),
        kind=kind)


def document_to_row(document):
    return {
        "id": document.id,
        "title": document.title,
        "body": document.body,
        "tags": list(document.tags),
        "updated_day": document.updated_day,
        "popularity": document.popularity,
        "feature_version": document.feature_version,
        "kind": document.kind,
    }


def parse_database_url(url):
    """Split a postgres URL into connection fields for logging."""
    parts = urlsplit(url)
    if parts.scheme not in ("postgres", "postgresql"):
        raise ValueError("database url scheme must be postgres")
    return {
        "scheme": parts.scheme,
        "host": parts.hostname or "localhost",
        "port": parts.port or 5432,
        "database": parts.path.lstrip("/") or "postgres",
        "user": parts.username or "",
        "options": dict(parse_qsl(parts.query)),
    }


def build_database_url(host, port, database, user, password="", options=None):
    authority = user
    if password:
        authority += ":" + password
    authority += "@%s:%d" % (host, int(port))
    query = urlencode(sorted((options or {}).items()))
    return urlunsplit(("postgres", authority, "/" + database, query, ""))


def redacted_database_url(url):
    """URL rendering safe for startup logs, password removed."""
    fields = parse_database_url(url)
    return "postgres://%s@%s:%d/%s" % (
        fields["user"], fields["host"], fields["port"], fields["database"])


def migration_plan(applied=()):
    """Ordered migration names that still need to run."""
    done = set(applied)
    return [name for name, _statements in MIGRATIONS if name not in done]
