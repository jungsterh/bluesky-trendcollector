import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    kafka_bootstrap: str
    posts_topic: str
    trends_topic: str
    partitions: int
    group_id: str
    database_url: str
    jetstream_url: str
    trends_url: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            kafka_bootstrap=os.getenv("KAFKA_BOOTSTRAP", "localhost:9092"),
            posts_topic=os.getenv("POSTS_TOPIC", "bsky.posts"),
            trends_topic=os.getenv("TRENDS_TOPIC", "bsky.trends"),
            partitions=int(os.getenv("TOPIC_PARTITIONS", "3")),
            group_id=os.getenv("CONSUMER_GROUP", "bsky-trend-writer"),
            database_url=os.getenv(
                "DATABASE_URL", "postgresql://app:app@localhost:5432/trends"
            ),
            jetstream_url=os.getenv(
                "JETSTREAM_URL", "wss://jetstream2.us-east.bsky.network/subscribe"
            ),
            trends_url=os.getenv(
                "TRENDS_URL",
                "https://public.api.bsky.app/xrpc/app.bsky.unspecced.getTrends",
            ),
        )
