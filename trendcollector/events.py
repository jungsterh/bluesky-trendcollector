"""Events that travel through Kafka, and their validation.

Two event types:
- PostEvent:     one Bluesky post that has at least one hashtag (from Jetstream).
- TrendSnapshot: one row of Bluesky's official trends list at one point in time.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime

MAX_TEXT = 300
MAX_TAGS_PER_POST = 20


class InvalidEvent(ValueError):
    """The message can never be stored. It goes to dead_letters."""


def _load(raw: bytes | None) -> dict:
    if raw is None:
        raise InvalidEvent("message has no value")
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidEvent(f"value is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise InvalidEvent("value is not a JSON object")
    return data


def _text(data: dict, name: str, *, optional: bool = False) -> str | None:
    value = data.get(name)
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        raise InvalidEvent(f"{name} must be a non-empty string")
    if len(value) > MAX_TEXT or "\x00" in value:
        raise InvalidEvent(f"{name} is too long or contains NUL")
    return value


def _time(data: dict, name: str, *, optional: bool = False) -> datetime | None:
    value = data.get(name)
    if value is None and optional:
        return None
    try:
        ts = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise InvalidEvent(f"{name} is not an ISO 8601 timestamp") from exc
    if ts.tzinfo is None:
        raise InvalidEvent(f"{name} must include a time zone")
    return ts


def _dump(obj) -> bytes:
    data = asdict(obj)
    for k, v in data.items():
        if isinstance(v, datetime):
            data[k] = v.isoformat()
        elif isinstance(v, tuple):
            data[k] = list(v)
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


@dataclass(frozen=True)
class PostEvent:
    uri: str
    did: str
    # Time Jetstream saw the post. Clients cannot set it, so trend windows use it.
    seen_at: datetime
    # Time the client says it wrote the post. Can be wrong or faked; kept for reference.
    created_at: str | None
    langs: tuple[str, ...]
    hashtags: tuple[str, ...]

    def to_json(self) -> bytes:
        return _dump(self)

    @classmethod
    def from_json(cls, raw: bytes | None) -> "PostEvent":
        data = _load(raw)
        uri = _text(data, "uri")
        if not uri.startswith("at://"):
            raise InvalidEvent("uri must start with at://")
        did = _text(data, "did")
        if not did.startswith("did:"):
            raise InvalidEvent("did must start with did:")
        tags = data.get("hashtags")
        if not isinstance(tags, list) or not tags or len(tags) > MAX_TAGS_PER_POST:
            raise InvalidEvent(f"hashtags must be a list of 1-{MAX_TAGS_PER_POST} strings")
        if not all(isinstance(t, str) and 0 < len(t) <= 64 and "\x00" not in t for t in tags):
            raise InvalidEvent("hashtags contains an invalid value")
        langs = data.get("langs") or []
        if not isinstance(langs, list) or not all(isinstance(x, str) and len(x) <= 20 for x in langs):
            raise InvalidEvent("langs must be a list of short strings")
        created = data.get("created_at")
        return cls(
            uri=uri,
            did=did,
            seen_at=_time(data, "seen_at"),
            created_at=created if isinstance(created, str) and len(created) <= 64 and "\x00" not in created else None,
            langs=tuple(langs[:3]),
            hashtags=tuple(dict.fromkeys(tags)),
        )


@dataclass(frozen=True)
class TrendSnapshot:
    topic: str
    display_name: str
    link: str | None
    started_at: datetime | None
    post_count: int
    status: str | None
    category: str | None
    # Same value for every row of one poll, so one poll = one snapshot.
    observed_at: datetime

    def to_json(self) -> bytes:
        return _dump(self)

    @classmethod
    def from_json(cls, raw: bytes | None) -> "TrendSnapshot":
        data = _load(raw)
        count = data.get("post_count")
        if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count < 2**31:
            raise InvalidEvent("post_count must be a non-negative integer")
        return cls(
            topic=_text(data, "topic"),
            display_name=_text(data, "display_name"),
            link=_text(data, "link", optional=True),
            started_at=_time(data, "started_at", optional=True),
            post_count=count,
            status=_text(data, "status", optional=True),
            category=_text(data, "category", optional=True),
            observed_at=_time(data, "observed_at"),
        )
