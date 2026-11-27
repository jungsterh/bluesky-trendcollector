"""Kafka producer with delivery acknowledgements.

acks=all: the broker confirms a message only after all in-sync replicas
have it. enable.idempotence=True: producer retries never write a message
two times. The delivery callback counts confirmations and errors.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass
class DeliveryStats:
    acked: int = 0
    failed: int = 0
    last_error: str | None = None


class AckedProducer:
    def __init__(self, bootstrap: str):
        from confluent_kafka import Producer

        self.stats = DeliveryStats()
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap,
                "acks": "all",
                "enable.idempotence": True,
                "linger.ms": 20,
                "compression.type": "zstd",
                "delivery.timeout.ms": 60000,
            }
        )

    def _on_delivery(self, err, msg) -> None:
        if err is None:
            self.stats.acked += 1
        else:
            self.stats.failed += 1
            self.stats.last_error = str(err)
            log.error("delivery failed for %s: %s", msg.topic(), err)

    def send(self, topic: str, key: bytes | None, value: bytes) -> None:
        while True:
            try:
                self._producer.produce(topic, key=key, value=value, on_delivery=self._on_delivery)
                break
            except BufferError:
                self._producer.poll(0.5)  # local queue full: wait for deliveries
        self._producer.poll(0)

    def flush(self, timeout: float = 30.0) -> int:
        """Wait for acknowledgements. Return the number still not confirmed."""
        return self._producer.flush(timeout)
