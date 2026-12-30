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

-- Small seed rows so a fresh compose stack answers queries against
-- real tables immediately. The bench corpus stays generated in code
-- from its seed; these rows only exercise the storage path.

INSERT INTO documents (id, title, body, tags, updated_day, popularity)
VALUES
    (1, 'laptop battery guide', 'laptop battery screen keyboard notes',
     ARRAY['laptop', 'battery'], 98, 7.5),
    (2, 'phone camera review', 'phone screen camera price digest',
     ARRAY['phone', 'camera'], 95, 6.0),
    (3, 'running shoes trail guide', 'running marathon trail shoes primer',
     ARRAY['running', 'shoes'], 90, 5.25),
    (4, 'coffee kitchen recipe', 'coffee recipe kitchen guide roundup',
     ARRAY['coffee', 'recipe'], 88, 4.0),
    (5, 'travel hotel flight guide', 'travel ticket hotel flight ledger',
     ARRAY['travel', 'hotel'], 92, 5.75)
ON CONFLICT (id) DO NOTHING;

INSERT INTO recommendation_cards
    (id, title, body, tags, updated_day, popularity)
VALUES
    (100001, 'laptop pick battery', 'laptop screen curated card',
     ARRAY['laptop', 'screen'], 99, 8.0),
    (100002, 'travel pick hotel', 'travel flight curated card',
     ARRAY['travel', 'flight'], 97, 6.5),
    (100003, 'running pick shoes', 'running trail curated card',
     ARRAY['running', 'trail'], 96, 6.25)
ON CONFLICT (id) DO NOTHING;

CREATE OR REPLACE VIEW query_status_rollup AS
SELECT status,
       count(*) AS queries,
       avg(latency_ms) AS mean_latency_ms,
       sum(CASE WHEN cache_hit THEN 1 ELSE 0 END) AS cache_hits
FROM query_log
GROUP BY status;
