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
