"""Acknowledge-and-store behaviour, against a real PostgreSQL and a fake Kafka."""

import psycopg
import pytest

from trendcollector.processor import Processor
from trendcollector.repository import Repository

from .conftest import count, make_post, make_trend
from .fakes import FakeSource

POSTS, TRENDS = "bsky.posts", "bsky.trends"


def make(conn, source, **kw) -> Processor:
    return Processor(source, lambda: conn, poll_timeout=0, **kw)


def test_stores_posts_hashtags_and_trends_then_acks(conn):
    source = FakeSource()
    source.publish(POSTS, make_post(("python", "rust")).to_json())
    source.publish(POSTS, make_post(("python",)).to_json(), partition=1)
    source.publish(TRENDS, make_trend().to_json())

    result = make(conn, source).process_batch()

    assert (result.received, result.stored) == (3, 3)
    assert count(conn, "posts") == 2
    assert count(conn, "post_hashtags") == 3
    assert count(conn, "trend_snapshots") == 1
    assert source.committed == {(POSTS, 0): 1, (POSTS, 1): 1, (TRENDS, 0): 1}


def test_ack_happens_only_after_rows_are_visible_to_other_sessions(conn, db_url):
    source = FakeSource()
    for _ in range(3):
        source.publish(POSTS, make_post().to_json())
    seen = []

    def check(_):
        with psycopg.connect(db_url) as other:
            seen.append(other.execute("SELECT count(*) FROM posts").fetchone()[0])

    source.before_commit = check
    make(conn, source).process_batch()
    assert seen == [3]


def test_crash_before_ack_then_redelivery_does_not_double_count(conn):
    source = FakeSource()
    source.publish(POSTS, make_post(("a", "b")).to_json())
    source.publish(TRENDS, make_trend().to_json())

    def crash(_):
        raise RuntimeError("killed before offset commit")

    source.before_commit = crash
    with pytest.raises(RuntimeError):
        make(conn, source).process_batch()

    source.before_commit = None
    source.restart()
    result = make(conn, source).process_batch()

    assert (result.stored, result.duplicates) == (0, 2)
    assert count(conn, "post_hashtags") == 2
    assert count(conn, "trend_snapshots") == 1
    assert source.committed_offset(POSTS) == 1


def test_jetstream_replay_after_reconnect_is_ignored(conn):
    """The firehose replays ~5 s after a reconnect: same uri, new offset."""
    source = FakeSource()
    post = make_post(("python",))
    source.publish(POSTS, post.to_json())
    source.publish(POSTS, post.to_json())

    result = make(conn, source).process_batch()

    assert (result.stored, result.duplicates) == (1, 1)
    assert count(conn, "post_hashtags") == 1


def test_bad_messages_go_to_dead_letters_and_do_not_block(conn):
    source = FakeSource()
    source.publish(POSTS, b"garbage", key=b"k")
    source.publish(POSTS, None)
    source.publish(POSTS, make_post().to_json())
    source.publish("some.other.topic", b"{}")

    result = make(conn, source).process_batch()

    assert (result.stored, result.dead_lettered) == (1, 3)
    errors = [r[0] for r in conn.execute("SELECT error FROM dead_letters ORDER BY id")]
    assert "not valid JSON" in errors[0] and "no value" in errors[1] and "unexpected topic" in errors[2]
    assert source.committed_offset(POSTS) == 3


def test_row_rejected_by_database_is_dead_lettered(conn, monkeypatch):
    source = FakeSource()
    good, bad = make_post(), make_post()
    source.publish(POSTS, good.to_json())
    source.publish(POSTS, bad.to_json())
    original = Repository.store_post

    def store(self, post, record):
        if post.uri == bad.uri:
            self.conn.execute("SELECT 1/0")
        return original(self, post, record)

    monkeypatch.setattr(Repository, "store_post", store)
    result = make(conn, source).process_batch()

    assert (result.stored, result.dead_lettered) == (1, 1)
    assert conn.execute("SELECT uri FROM posts").fetchall() == [(good.uri,)]


def test_transient_db_error_rolls_back_rewinds_and_retries(conn, monkeypatch):
    source = FakeSource()
    for _ in range(3):
        source.publish(POSTS, make_post().to_json())
    original = Repository.store_post
    calls = {"n": 0}

    def flaky(self, post, record):
        calls["n"] += 1
        if calls["n"] == 3:
            raise psycopg.OperationalError("server closed the connection")
        return original(self, post, record)

    monkeypatch.setattr(Repository, "store_post", flaky)
    processor = make(conn, source)

    with pytest.raises(psycopg.OperationalError):
        processor.process_batch()
    assert count(conn, "posts") == 0
    assert source.commit_calls == []
    assert source.position[(POSTS, 0)] == 0

    assert processor.process_batch().stored == 3
    assert source.committed_offset(POSTS) == 3


def test_reconnects_when_connection_is_closed(db_url, conn):
    source = FakeSource()
    source.publish(POSTS, make_post().to_json())
    opened = []

    def connect():
        c = psycopg.connect(db_url, autocommit=True)
        opened.append(c)
        return c

    processor = Processor(source, connect, poll_timeout=0)
    processor.conn.close()
    processor.process_batch()
    assert len(opened) == 2 and count(conn, "posts") == 1
    for c in opened:
        c.close()
