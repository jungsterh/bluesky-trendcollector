"""Stream new Bluesky posts from Jetstream into Kafka (only posts with hashtags).

Usage:
    python -m trendcollector.firehose                # run until stopped
    python -m trendcollector.firehose --seconds 600  # run for 10 minutes
    python -m trendcollector.firehose --lang en      # only posts tagged English

After a disconnect it reconnects with a cursor 5 seconds before the last
message, so no posts are missed. The few repeated posts are ignored by the
consumer (posts.uri is the primary key).
"""

from __future__ import annotations

import argparse
import logging
import random
import signal
import threading
import time

from .admin import ensure_topic
from .config import Settings
from .jetstream import jetstream_time_us, parse_jetstream, stream
from .kafka_out import AckedProducer

log = logging.getLogger(__name__)
REPLAY_US = 5_000_000


def run(settings: Settings, stop: threading.Event, lang: str | None = None, deadline: float | None = None) -> None:
    producer = AckedProducer(settings.kafka_bootstrap)
    cursor: int | None = None
    seen = sent = bad = 0
    last_log = time.monotonic()
    backoff = 1.0

    while not stop.is_set() and (deadline is None or time.monotonic() < deadline):
        try:
            log.info("connecting to %s (cursor=%s)", settings.jetstream_url, cursor)
            for message in stream(settings.jetstream_url, cursor):
                backoff = 1.0
                seen += 1
                time_us = jetstream_time_us(message)
                if time_us:
                    cursor = time_us - REPLAY_US
                try:
                    post = parse_jetstream(message)
                except ValueError:
                    bad += 1
                    continue
                if post and post.hashtags and (lang is None or lang in post.langs):
                    producer.send(settings.posts_topic, post.did.encode(), post.to_json())
                    sent += 1
                if time.monotonic() - last_log > 30:
                    log.info("jetstream messages=%d sent=%d acked=%d failed=%d bad=%d",
                             seen, sent, producer.stats.acked, producer.stats.failed, bad)
                    last_log = time.monotonic()
                if stop.is_set() or (deadline is not None and time.monotonic() >= deadline):
                    break
        except Exception as exc:  # network errors: reconnect with backoff
            log.warning("jetstream connection lost: %s; retry in %.0fs", exc, backoff)
            stop.wait(backoff + random.random())
            backoff = min(backoff * 2, 60)

    remaining = producer.flush()
    log.info("stopped: sent=%d acked=%d failed=%d not_confirmed=%d",
             sent, producer.stats.acked, producer.stats.failed, remaining)


def main() -> None:
    parser = argparse.ArgumentParser(description="Jetstream -> Kafka")
    parser.add_argument("--lang", help="only posts with this language code, e.g. en")
    parser.add_argument("--seconds", type=float, help="stop after this many seconds")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env()
    ensure_topic(settings.kafka_bootstrap, settings.posts_topic, settings.partitions)

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    deadline = time.monotonic() + args.seconds if args.seconds else None
    run(settings, stop, args.lang, deadline)


if __name__ == "__main__":
    main()
