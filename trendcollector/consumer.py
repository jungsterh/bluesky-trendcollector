"""Consume posts and trend snapshots from Kafka and store them in PostgreSQL.

Usage:
    python -m trendcollector.consumer

Stops cleanly on SIGINT / SIGTERM: the current batch finishes (stored and
acknowledged) before the process exits.
"""

from __future__ import annotations

import logging
import signal
import threading

from .admin import ensure_topic
from .config import Settings
from .db import apply_schema, connect
from .processor import Processor
from .source import KafkaSource

log = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    s = Settings.from_env()

    with connect(s.database_url) as conn:
        apply_schema(conn)
    for topic in (s.posts_topic, s.trends_topic):
        ensure_topic(s.kafka_bootstrap, topic, s.partitions)

    source = KafkaSource(s.kafka_bootstrap, s.group_id, [s.posts_topic, s.trends_topic])
    processor = Processor(
        source, lambda: connect(s.database_url), posts_topic=s.posts_topic, trends_topic=s.trends_topic
    )

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    log.info("consuming %s, %s as group %s", s.posts_topic, s.trends_topic, s.group_id)
    try:
        processor.run(stop)
    finally:
        source.close()
        processor.conn.close()
        log.info("stopped")


if __name__ == "__main__":
    main()
