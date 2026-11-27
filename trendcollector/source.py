"""Where records come from.

The processor only needs four operations from Kafka: poll a batch, commit
offsets (the acknowledgement), rewind, and close. `MessageSource` names them,
so tests can use an in-memory fake and production uses `KafkaSource`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

log = logging.getLogger(__name__)

# (topic, partition) -> offset
Offsets = dict[tuple[str, int], int]


@dataclass(frozen=True)
class Record:
    topic: str
    partition: int
    offset: int
    key: bytes | None
    value: bytes | None


class MessageSource(Protocol):
    def poll_batch(self, max_messages: int, timeout: float) -> list[Record]: ...

    def commit(self, offsets: Offsets) -> None:
        """Acknowledge: offsets are the NEXT offset to read for each partition."""

    def rewind(self, offsets: Offsets) -> None:
        """Move the read position back so the same records come again."""

    def close(self) -> None: ...


class KafkaSource:
    def __init__(self, bootstrap: str, group_id: str, topics: list[str]):
        from confluent_kafka import Consumer

        self._consumer = Consumer(
            {
                "bootstrap.servers": bootstrap,
                "group.id": group_id,
                # We acknowledge by hand, only after the database commit.
                "enable.auto.commit": False,
                "enable.auto.offset.store": False,
                # A new consumer group starts at the oldest message.
                "auto.offset.reset": "earliest",
                # Do not read messages from aborted producer transactions.
                "isolation.level": "read_committed",
            }
        )
        self._consumer.subscribe(topics)

    def poll_batch(self, max_messages: int, timeout: float) -> list[Record]:
        from confluent_kafka import KafkaError, KafkaException

        records: list[Record] = []
        for msg in self._consumer.consume(num_messages=max_messages, timeout=timeout):
            err = msg.error()
            if err is not None:
                if err.code() == KafkaError._PARTITION_EOF:
                    continue
                if err.fatal():
                    raise KafkaException(err)
                log.warning("kafka error (client will retry): %s", err)
                continue
            records.append(
                Record(msg.topic(), msg.partition(), msg.offset(), msg.key(), msg.value())
            )
        return records

    def commit(self, offsets: Offsets) -> None:
        from confluent_kafka import KafkaException, TopicPartition

        tps = [TopicPartition(t, p, o) for (t, p), o in offsets.items()]
        try:
            self._consumer.commit(offsets=tps, asynchronous=False)
        except KafkaException as exc:
            # The rows are already in PostgreSQL. If this commit is lost
            # (for example, during a rebalance), Kafka delivers the records
            # again and the idempotent insert ignores them.
            log.warning("offset commit failed, records may be redelivered: %s", exc)

    def rewind(self, offsets: Offsets) -> None:
        from confluent_kafka import KafkaException, TopicPartition

        for (topic, partition), offset in offsets.items():
            try:
                self._consumer.seek(TopicPartition(topic, partition, offset))
            except KafkaException as exc:
                # Partition is no longer ours. The new owner starts from the
                # last committed offset, which is what we want.
                log.info("could not rewind %s[%d]: %s", topic, partition, exc)

    def close(self) -> None:
        self._consumer.close()
