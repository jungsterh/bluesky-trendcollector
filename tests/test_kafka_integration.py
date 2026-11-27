"""End-to-end test against a real Kafka broker (no Bluesky network needed).

Runs only when KAFKA_BOOTSTRAP is set (GitHub Actions and docker compose
provide one). Skipped otherwise.
"""

import os
import time
import uuid

import pytest

from trendcollector.admin import ensure_topic
from trendcollector.kafka_out import AckedProducer
from trendcollector.processor import Processor
from trendcollector.source import KafkaSource

from .conftest import count, make_post, make_trend

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP")
pytestmark = pytest.mark.skipif(not BOOTSTRAP, reason="KAFKA_BOOTSTRAP not set")


def test_produce_consume_store_and_ack(conn):
    suffix = uuid.uuid4().hex[:8]
    posts, trends, group = f"it.posts.{suffix}", f"it.trends.{suffix}", f"it-{suffix}"
    for topic in (posts, trends):
        ensure_topic(BOOTSTRAP, topic, partitions=3)

    producer = AckedProducer(BOOTSTRAP)
    for _ in range(20):
        p = make_post(("python", "kafka"))
        producer.send(posts, p.did.encode(), p.to_json())
    producer.send(trends, b"t", make_trend().to_json())
    producer.send(posts, b"bad", b"not json")
    assert producer.flush() == 0
    assert (producer.stats.acked, producer.stats.failed) == (22, 0)

    def processor():
        source = KafkaSource(BOOTSTRAP, group, [posts, trends])
        return source, Processor(source, lambda: conn, posts_topic=posts, trends_topic=trends)

    source, proc = processor()
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        proc.process_batch()
        if count(conn, "posts") == 20 and count(conn, "trend_snapshots") == 1 and count(conn, "dead_letters") == 1:
            break
    source.close()
    assert count(conn, "post_hashtags") == 40
    assert count(conn, "trend_snapshots") == 1
    assert count(conn, "dead_letters") == 1

    # Same group again: offsets were committed, nothing is redelivered.
    source, proc = processor()
    redelivered = sum(proc.process_batch().received for _ in range(10))
    source.close()
    assert redelivered == 0
