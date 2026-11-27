-- Ranking functions for fast-rising topics. Safe to run more than one time.

-- Hashtags that grow fastest now, compared with their own recent past.
--
--   recent_posts   = posts with the tag in the last p_recent (default 30 min)
--   baseline_posts = posts with the tag in the p_baseline before that (default 3 h)
--   expected_posts = baseline_posts scaled to the length of p_recent
--   growth         = (recent_posts + 1) / (expected_posts + 1)
--
-- The +1 stops a tag with 1 post (after 0) from looking like infinite growth.
-- p_min_authors removes tags pushed by one or two accounts (spam, bots).
CREATE OR REPLACE FUNCTION rising_hashtags(
    p_as_of       timestamptz DEFAULT now(),
    p_recent      interval    DEFAULT '30 minutes',
    p_baseline    interval    DEFAULT '3 hours',
    p_min_authors int         DEFAULT 5,
    p_limit       int         DEFAULT 10
)
RETURNS TABLE (
    tag            text,
    recent_posts   bigint,
    recent_authors bigint,
    baseline_posts bigint,
    expected_posts numeric,
    growth         numeric
)
LANGUAGE sql STABLE
AS $$
    WITH counts AS (
        SELECT h.tag,
               count(*)              FILTER (WHERE h.seen_at >= p_as_of - p_recent) AS recent_posts,
               count(DISTINCT h.did) FILTER (WHERE h.seen_at >= p_as_of - p_recent) AS recent_authors,
               count(*)              FILTER (WHERE h.seen_at <  p_as_of - p_recent) AS baseline_posts
        FROM post_hashtags h
        WHERE h.seen_at >= p_as_of - p_recent - p_baseline
          AND h.seen_at <  p_as_of
        GROUP BY h.tag
    ),
    scored AS (
        SELECT c.*,
               c.baseline_posts * extract(epoch FROM p_recent) / extract(epoch FROM p_baseline) AS expected
        FROM counts c
        WHERE c.recent_authors >= p_min_authors
    )
    SELECT s.tag,
           s.recent_posts,
           s.recent_authors,
           s.baseline_posts,
           round(s.expected, 2),
           round((s.recent_posts + 1) / (s.expected + 1), 2)
    FROM scored s
    ORDER BY (s.recent_posts + 1) / (s.expected + 1) DESC, s.recent_posts DESC, s.tag
    LIMIT p_limit
$$;

-- Bluesky's official trends that gain posts fastest.
-- Compares the newest poll with the oldest poll inside p_lookback.
-- A topic needs at least two polls to have a growth value.
CREATE OR REPLACE FUNCTION rising_official_trends(
    p_as_of    timestamptz DEFAULT now(),
    p_lookback interval    DEFAULT '1 hour',
    p_limit    int         DEFAULT 10
)
RETURNS TABLE (
    topic              text,
    display_name       text,
    status             text,
    category           text,
    post_count         int,
    earlier_post_count int,
    gained             int,
    gained_per_hour    numeric,
    link               text
)
LANGUAGE sql STABLE
AS $$
    WITH last_poll AS (
        SELECT max(observed_at) AS at FROM trend_snapshots WHERE observed_at <= p_as_of
    ),
    latest AS (
        SELECT s.* FROM trend_snapshots s JOIN last_poll lp ON s.observed_at = lp.at
    )
    SELECT l.topic,
           l.display_name,
           l.status,
           l.category,
           l.post_count,
           e.post_count,
           l.post_count - e.post_count,
           round((l.post_count - e.post_count)
                 / (extract(epoch FROM l.observed_at - e.observed_at) / 3600), 1),
           l.link
    FROM latest l
    CROSS JOIN LATERAL (
        SELECT s.post_count, s.observed_at
        FROM trend_snapshots s
        WHERE s.topic = l.topic
          AND s.observed_at >= l.observed_at - p_lookback
          AND s.observed_at <  l.observed_at
        ORDER BY s.observed_at
        LIMIT 1
    ) e
    ORDER BY 8 DESC, l.post_count DESC
    LIMIT p_limit
$$;
