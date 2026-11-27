"""Firehose loop: filtering, Kafka keys and reconnect cursor (no network)."""

import json
import threading

from trendcollector import firehose
from trendcollector.config import Settings
from trendcollector.events import PostEvent


def jet(rkey, time_us, text, langs=("en",)):
    return json.dumps({
        "did": "did:plc:author1", "time_us": time_us, "kind": "commit",
        "commit": {"operation": "create", "collection": "app.bsky.feed.post", "rkey": rkey,
                   "record": {"text": text, "langs": list(langs)}},
    })


class FakeProducer:
    def __init__(self, _bootstrap):
        self.sent = []
        self.stats = type("S", (), {"acked": 0, "failed": 0})()

    def send(self, topic, key, value):
        self.sent.append((topic, key, PostEvent.from_json(value)))

    def flush(self, timeout=30.0):
        return 0


def test_sends_only_tagged_posts_and_resumes_with_cursor(monkeypatch):
    calls = []
    producers = []
    stop = threading.Event()

    def fake_stream(url, cursor=None):
        calls.append(cursor)
        if len(calls) == 1:
            yield jet("a", 10_000_000, "hello #Python")
            yield jet("b", 11_000_000, "no tags")
            yield "{broken json"
            yield jet("c", 12_000_000, "hola #python", langs=("es",))
            raise ConnectionError("network dropped")
        yield jet("d", 13_000_000, "back #rust")
        stop.set()

    def make_producer(bootstrap):
        p = FakeProducer(bootstrap)
        producers.append(p)
        return p

    monkeypatch.setattr(firehose, "stream", fake_stream)
    monkeypatch.setattr(firehose, "AckedProducer", make_producer)
    monkeypatch.setattr(stop, "wait", lambda _t: None)  # no real sleep on backoff

    firehose.run(Settings.from_env(), stop, lang="en")

    sent = producers[0].sent
    assert [(t, k) for t, k, _ in sent] == [("bsky.posts", b"did:plc:author1")] * 2
    assert [p.hashtags for _, _, p in sent] == [("python",), ("rust",)]  # "es" post filtered out
    # Reconnect starts 5 s before the last message seen (time_us 12_000_000).
    assert calls == [None, 12_000_000 - firehose.REPLAY_US]
