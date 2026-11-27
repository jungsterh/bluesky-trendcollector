"""In-memory stand-in for Kafka topics and one consumer group.

It keeps the parts of Kafka that matter for acknowledgement:
- each (topic, partition) is an append-only log with offsets,
- the consumer has a read position per partition,
- the group has a committed offset per partition,
- after a restart, reading starts again at the committed offset.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Callable

from trendcollector.source import Offsets, Record


class FakeSource:
    def __init__(self):
        self.log: dict[tuple[str, int], list[Record]] = defaultdict(list)
        self.position: Offsets = {}
        self.committed: Offsets = {}
        self.commit_calls: list[Offsets] = []
        self.before_commit: Callable[[Offsets], None] | None = None

    # --- test helpers -------------------------------------------------
    def publish(self, topic: str, value: bytes | None, partition: int = 0, key: bytes | None = None) -> Record:
        tp = (topic, partition)
        record = Record(topic, partition, len(self.log[tp]), key, value)
        self.log[tp].append(record)
        return record

    def restart(self) -> None:
        """Simulate a consumer crash/restart: forget in-memory positions."""
        self.position.clear()

    def committed_offset(self, topic: str, partition: int = 0) -> int:
        return self.committed.get((topic, partition), 0)

    # --- MessageSource ------------------------------------------------
    def poll_batch(self, max_messages: int, timeout: float) -> list[Record]:
        out: list[Record] = []
        for tp in sorted(self.log):
            pos = self.position.get(tp, self.committed.get(tp, 0))
            take = self.log[tp][pos : pos + (max_messages - len(out))]
            out.extend(take)
            self.position[tp] = pos + len(take)
            if len(out) >= max_messages:
                break
        return out

    def commit(self, offsets: Offsets) -> None:
        if self.before_commit:
            self.before_commit(offsets)
        self.commit_calls.append(dict(offsets))
        self.committed.update(offsets)

    def rewind(self, offsets: Offsets) -> None:
        self.position.update(offsets)

    def close(self) -> None:
        pass
