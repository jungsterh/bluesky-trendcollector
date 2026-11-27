import os
import uuid
from datetime import datetime, timezone

import psycopg
import pytest

from trendcollector.db import apply_schema
from trendcollector.events import PostEvent, TrendSnapshot

DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    os.getenv("DATABASE_URL", "postgresql://app:app@localhost:5432/trends_test"),
)


@pytest.fixture(scope="session")
def db_url() -> str:
    try:
        psycopg.connect(DATABASE_URL, connect_timeout=3).close()
    except psycopg.OperationalError as exc:
        pytest.skip(f"PostgreSQL not reachable at {DATABASE_URL}: {exc}")
    return DATABASE_URL


@pytest.fixture
def conn(db_url):
    """A fresh schema for every test."""
    with psycopg.connect(db_url, autocommit=True) as c:
        c.execute("DROP TABLE IF EXISTS post_hashtags, posts, trend_snapshots, dead_letters CASCADE")
        apply_schema(c)
        yield c


def count(conn, table: str) -> int:
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def make_post(tags=("python",), did=None, seen_at=None, langs=("en",)) -> PostEvent:
    did = did or f"did:plc:{uuid.uuid4().hex[:24]}"
    return PostEvent(
        uri=f"at://{did}/app.bsky.feed.post/{uuid.uuid4().hex[:13]}",
        did=did,
        seen_at=seen_at or datetime.now(timezone.utc),
        created_at="2026-11-26T12:00:00.000Z",
        langs=tuple(langs),
        hashtags=tuple(tags),
    )


def make_trend(topic="thanksgiving", post_count=1000, observed_at=None, **kw) -> TrendSnapshot:
    return TrendSnapshot(
        topic=topic,
        display_name=kw.get("display_name", topic.title()),
        link=kw.get("link", f"https://bsky.app/profile/trending.bsky.app/feed/{topic}"),
        started_at=kw.get("started_at"),
        post_count=post_count,
        status=kw.get("status", "hot"),
        category=kw.get("category", "other"),
        observed_at=observed_at or datetime.now(timezone.utc),
    )
