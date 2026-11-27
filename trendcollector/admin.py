"""Create the Kafka topic from code, so no manual setup is needed."""

import logging

log = logging.getLogger(__name__)


def ensure_topic(bootstrap: str, topic: str, partitions: int = 3, replication: int = 1) -> None:
    from confluent_kafka import KafkaError, KafkaException
    from confluent_kafka.admin import AdminClient, NewTopic

    admin = AdminClient({"bootstrap.servers": bootstrap})
    futures = admin.create_topics(
        [NewTopic(topic, num_partitions=partitions, replication_factor=replication)]
    )
    try:
        futures[topic].result(timeout=30)
        log.info("created topic %s with %d partitions", topic, partitions)
    except KafkaException as exc:
        if exc.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
            raise
