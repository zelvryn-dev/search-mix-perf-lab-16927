-- Searchmix storage schema, applied by the postgres entrypoint on
-- first volume initialization. Tables mirror the statement builders
-- in workspace/searchmix/storage.py.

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
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT documents_updated_day_nonneg CHECK (updated_day >= 0),
    CONSTRAINT documents_popularity_finite CHECK (popularity >= 0)
);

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
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT cards_updated_day_nonneg CHECK (updated_day >= 0),
    CONSTRAINT cards_popularity_finite CHECK (popularity >= 0)
);

CREATE TABLE IF NOT EXISTS query_log (
    id BIGSERIAL PRIMARY KEY,
    raw_query TEXT NOT NULL,
    normalized_terms TEXT[] NOT NULL DEFAULT '{}',
    status TEXT NOT NULL,
    result_count INTEGER NOT NULL DEFAULT 0,
    cache_hit BOOLEAN NOT NULL DEFAULT FALSE,
    latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT query_log_status_known
        CHECK (status IN ('ok', 'empty_query', 'no_recall')),
    CONSTRAINT query_log_latency_nonneg CHECK (latency_ms >= 0)
);

CREATE TABLE IF NOT EXISTS cache_entries (
    cache_key TEXT PRIMARY KEY,
    normalized_terms TEXT[] NOT NULL DEFAULT '{}',
    payload JSONB NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS documents_tags_idx
    ON documents USING GIN (tags);
CREATE INDEX IF NOT EXISTS cards_tags_idx
    ON recommendation_cards USING GIN (tags);
CREATE INDEX IF NOT EXISTS documents_popularity_idx
    ON documents (popularity DESC, id ASC);
CREATE INDEX IF NOT EXISTS query_log_created_idx
    ON query_log (created_at DESC);
CREATE INDEX IF NOT EXISTS query_log_status_idx
    ON query_log (status, created_at DESC);
CREATE INDEX IF NOT EXISTS cache_entries_expiry_idx
    ON cache_entries (expires_at);
