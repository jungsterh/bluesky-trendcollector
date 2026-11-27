"""Poll Bluesky's official trends list and send each poll to Kafka.

Usage:
    python -m trendcollector.trends_poller              # every 5 minutes
    python -m trendcollector.trends_poller --interval 60
    python -m trendcollector.trends_poller --once
"""

from __future__ import annotations

import argparse
import logging
import signal
import threading
from datetime import datetime, timezone

from .admin import ensure_topic
from .bsky_trends import fetch_trends, parse_trends
from .config import Settings
from .kafka_out import AckedProducer

log = logging.getLogger(__name__)


def poll_once(settings: Settings, producer: AckedProducer) -> int:
    observed_at = datetime.now(timezone.utc).replace(microsecond=0)
    trends = parse_trends(fetch_trends(settings.trends_url, limit=25), observed_at)
    for trend in trends:
        producer.send(settings.trends_topic, trend.topic.encode(), trend.to_json())
    remaining = producer.flush()
    if remaining:
        raise RuntimeError(f"{remaining} trend messages not confirmed by Kafka")
    log.info("poll %s: %d trends sent and acknowledged", observed_at.isoformat(), len(trends))
    return len(trends)


def main() -> None:
    parser = argparse.ArgumentParser(description="getTrends -> Kafka")
    parser.add_argument("--interval", type=float, default=300, help="seconds between polls")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env()
    ensure_topic(settings.kafka_bootstrap, settings.trends_topic, settings.partitions)
    producer = AckedProducer(settings.kafka_bootstrap)

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    while not stop.is_set():
        try:
            poll_once(settings, producer)
        except Exception as exc:
            log.warning("poll failed: %s", exc)
        if args.once:
            break
        stop.wait(args.interval)


if __name__ == "__main__":
    main()
