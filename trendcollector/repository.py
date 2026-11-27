import psycopg

from .events import PostEvent, TrendSnapshot
from .source import Record

INSERT_POST = """
INSERT INTO posts (uri, did, seen_at, created_at, langs, kafka_topic, kafka_partition, kafka_offset)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (uri) DO NOTHING
"""

INSERT_TAG = """
INSERT INTO post_hashtags (uri, tag, did, seen_at)
VALUES (%s, %s, %s, %s)
ON CONFLICT DO NOTHING
"""

INSERT_TREND = """
INSERT INTO trend_snapshots (
    topic, observed_at, display_name, link, started_at, post_count, status, category,
    kafka_topic, kafka_partition, kafka_offset
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (topic, observed_at) DO NOTHING
"""

INSERT_DEAD_LETTER = """
INSERT INTO dead_letters (kafka_topic, kafka_partition, kafka_offset, raw_key, raw_value, error)
VALUES (%s, %s, %s, %s, %s, %s)
ON CONFLICT (kafka_topic, kafka_partition, kafka_offset) DO NOTHING
"""


class Repository:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def store_post(self, post: PostEvent, record: Record) -> bool:
        """Insert the post and its hashtags. Return False if already stored."""
        cur = self.conn.execute(
            INSERT_POST,
            (post.uri, post.did, post.seen_at, post.created_at, list(post.langs),
             record.topic, record.partition, record.offset),
        )
        if cur.rowcount != 1:
            return False
        with self.conn.cursor() as c:
            c.executemany(INSERT_TAG, [(post.uri, tag, post.did, post.seen_at) for tag in post.hashtags])
        return True

    def store_trend(self, trend: TrendSnapshot, record: Record) -> bool:
        cur = self.conn.execute(
            INSERT_TREND,
            (trend.topic, trend.observed_at, trend.display_name, trend.link, trend.started_at,
             trend.post_count, trend.status, trend.category,
             record.topic, record.partition, record.offset),
        )
        return cur.rowcount == 1

    def store_dead_letter(self, record: Record, error: str) -> None:
        self.conn.execute(
            INSERT_DEAD_LETTER,
            (record.topic, record.partition, record.offset, record.key, record.value, error),
        )
