-- Schema for the Bluesky trend collector. Safe to run more than one time.

-- One row per post that has at least one hashtag. No post text is stored.
-- uri is the idempotency key: a redelivered post is ignored.
CREATE TABLE IF NOT EXISTS posts (
    uri             TEXT        PRIMARY KEY,
    did             TEXT        NOT NULL,
    seen_at         TIMESTAMPTZ NOT NULL,   -- Jetstream time; trend windows use this
    created_at      TEXT,                   -- client-supplied; may be wrong
    langs           TEXT[]      NOT NULL DEFAULT '{}',
    kafka_topic     TEXT        NOT NULL,
    kafka_partition INT         NOT NULL,
    kafka_offset    BIGINT      NOT NULL,
    stored_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per (post, hashtag). did and seen_at are copied here so the
-- window queries read one table with one index.
CREATE TABLE IF NOT EXISTS post_hashtags (
    uri     TEXT        NOT NULL REFERENCES posts (uri) ON DELETE CASCADE,
    tag     TEXT        NOT NULL,
    did     TEXT        NOT NULL,
    seen_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (uri, tag)
);
CREATE INDEX IF NOT EXISTS post_hashtags_tag_seen_idx ON post_hashtags (tag, seen_at);
CREATE INDEX IF NOT EXISTS post_hashtags_seen_idx ON post_hashtags (seen_at);

-- Bluesky's official trends list, one row per topic per poll.
CREATE TABLE IF NOT EXISTS trend_snapshots (
    topic           TEXT        NOT NULL,
    observed_at     TIMESTAMPTZ NOT NULL,
    display_name    TEXT        NOT NULL,
    link            TEXT,
    started_at      TIMESTAMPTZ,
    post_count      INT         NOT NULL,
    status          TEXT,
    category        TEXT,
    kafka_topic     TEXT        NOT NULL,
    kafka_partition INT         NOT NULL,
    kafka_offset    BIGINT      NOT NULL,
    PRIMARY KEY (topic, observed_at)
);
CREATE INDEX IF NOT EXISTS trend_snapshots_observed_idx ON trend_snapshots (observed_at);

-- Messages that can never be stored. They are acknowledged so they do not
-- block the partition.
CREATE TABLE IF NOT EXISTS dead_letters (
    id              BIGSERIAL   PRIMARY KEY,
    kafka_topic     TEXT        NOT NULL,
    kafka_partition INT         NOT NULL,
    kafka_offset    BIGINT      NOT NULL,
    raw_key         BYTEA,
    raw_value       BYTEA,
    error           TEXT        NOT NULL,
    failed_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (kafka_topic, kafka_partition, kafka_offset)
);
