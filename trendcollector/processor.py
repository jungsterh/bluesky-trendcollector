"""Read a batch from Kafka, store it in PostgreSQL, then acknowledge.

Delivery guarantee: at-least-once from Kafka + idempotent insert in
PostgreSQL (key: post uri, or topic + poll time) = each event stored one time.

For each batch:
1. Poll up to `max_batch` records (from both topics).
2. One database transaction:
   - valid post   -> posts + post_hashtags (ON CONFLICT DO NOTHING)
   - valid trend  -> trend_snapshots      (ON CONFLICT DO NOTHING)
   - invalid      -> dead_letters
   - row the database rejects -> dead_letters (savepoint undoes only that row)
3. COMMIT.
4. Commit Kafka offsets = the acknowledgement.

Crash between 3 and 4 -> Kafka redelivers -> inserts do nothing -> no duplicates.
Transient database error -> rollback, rewind to batch start, retry with backoff.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Callable

import psycopg

from .events import InvalidEvent, PostEvent, TrendSnapshot
from .repository import Repository
from .source import MessageSource, Offsets, Record

log = logging.getLogger(__name__)


@dataclass
class BatchResult:
    received: int = 0
    stored: int = 0
    duplicates: int = 0
    dead_lettered: int = 0


def offset_range(records: list[Record]) -> tuple[Offsets, Offsets]:
    """Return (first offset, next offset to read) for each partition."""
    first: Offsets = {}
    following: Offsets = {}
    for r in records:
        key = (r.topic, r.partition)
        first[key] = min(first.get(key, r.offset), r.offset)
        following[key] = max(following.get(key, 0), r.offset + 1)
    return first, following


class Processor:
    def __init__(
        self,
        source: MessageSource,
        connect: Callable[[], psycopg.Connection],
        *,
        posts_topic: str = "bsky.posts",
        trends_topic: str = "bsky.trends",
        max_batch: int = 500,
        poll_timeout: float = 1.0,
    ):
        self.source = source
        self._connect = connect
        self.posts_topic = posts_topic
        self.trends_topic = trends_topic
        self.max_batch = max_batch
        self.poll_timeout = poll_timeout
        self.conn = connect()
        self.repo = Repository(self.conn)

    def _ensure_connection(self) -> None:
        if self.conn.closed or self.conn.broken:
            log.info("reconnecting to PostgreSQL")
            self.conn = self._connect()
            self.repo = Repository(self.conn)

    def process_batch(self) -> BatchResult:
        self._ensure_connection()
        records = self.source.poll_batch(self.max_batch, self.poll_timeout)
        result = BatchResult(received=len(records))
        if not records:
            return result

        first, following = offset_range(records)
        try:
            with self.conn.transaction():
                for record in records:
                    self._handle(record, result)
        except psycopg.Error:
            self.source.rewind(first)  # nothing stored, nothing acknowledged
            raise

        self.source.commit(following)  # DB commit is durable: acknowledge now
        return result

    def _handle(self, record: Record, result: BatchResult) -> None:
        try:
            if record.topic == self.posts_topic:
                event, store = PostEvent.from_json(record.value), self.repo.store_post
            elif record.topic == self.trends_topic:
                event, store = TrendSnapshot.from_json(record.value), self.repo.store_trend
            else:
                raise InvalidEvent(f"unexpected topic {record.topic!r}")
        except InvalidEvent as exc:
            self._dead_letter(record, str(exc), result)
            return

        try:
            with self.conn.transaction():  # savepoint
                inserted = store(event, record)
        except (psycopg.DataError, psycopg.IntegrityError) as exc:
            self._dead_letter(record, f"database rejected row: {exc}", result)
            return

        if inserted:
            result.stored += 1
        else:
            result.duplicates += 1

    def _dead_letter(self, record: Record, error: str, result: BatchResult) -> None:
        log.warning("dead letter %s[%d]@%d: %s", record.topic, record.partition, record.offset, error)
        self.repo.store_dead_letter(record, error)
        result.dead_lettered += 1

    def run(self, stop: threading.Event, max_backoff: float = 30.0) -> None:
        delay = 1.0
        while not stop.is_set():
            try:
                result = self.process_batch()
            except psycopg.Error as exc:
                log.warning("database error, retry in %.0fs: %s", delay, exc)
                stop.wait(delay)
                delay = min(delay * 2, max_backoff)
                continue
            delay = 1.0
            if result.received:
                log.info(
                    "batch: received=%d stored=%d duplicates=%d dead_lettered=%d",
                    result.received, result.stored, result.duplicates, result.dead_lettered,
                )
