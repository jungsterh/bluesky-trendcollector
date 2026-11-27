"""Read new Bluesky posts from Jetstream and pull out their hashtags.

Jetstream is Bluesky's public JSON firehose. No login is needed:
    wss://jetstream2.us-east.bsky.network/subscribe?wantedCollections=app.bsky.feed.post

One message looks like:
    {"did": "did:plc:...", "time_us": 1764200000000000, "kind": "commit",
     "commit": {"operation": "create", "collection": "app.bsky.feed.post",
                "rkey": "3l...", "record": {"text": "...", "langs": ["en"],
                "facets": [{"features": [{"$type": "app.bsky.richtext.facet#tag", "tag": "python"}]}]}}}
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
from typing import Iterator
from urllib.parse import urlencode

from .events import MAX_TAGS_PER_POST, PostEvent

POST_COLLECTION = "app.bsky.feed.post"
TAG_FEATURE = "app.bsky.richtext.facet#tag"

# "#word" at the start of the text or after a space or "(".
# Stops at spaces and common punctuation.
HASHTAG_RE = re.compile(r"(?:^|(?<=[\s(]))#([^\s#.,!?;:()\[\]{}\"'<>]{1,64})")


def normalize_tag(tag: str) -> str | None:
    tag = unicodedata.normalize("NFKC", tag).strip().lstrip("#").casefold()
    tag = tag.rstrip("’'\"…-_")
    if not 1 <= len(tag) <= 64 or tag.isdigit() or "\x00" in tag:
        return None
    return tag


def extract_hashtags(record: dict) -> tuple[str, ...]:
    raw: list[str] = []
    # 1. Rich-text tag facets (what the Bluesky app creates).
    for facet in record.get("facets") or []:
        if not isinstance(facet, dict):
            continue
        for feature in facet.get("features") or []:
            if isinstance(feature, dict) and feature.get("$type") == TAG_FEATURE:
                if isinstance(feature.get("tag"), str):
                    raw.append(feature["tag"])
    # 2. Extra tags that are not in the text (post "tags" field).
    for tag in record.get("tags") or []:
        if isinstance(tag, str):
            raw.append(tag)
    # 3. "#word" in the text, for clients that do not write facets.
    text = record.get("text")
    if isinstance(text, str):
        raw.extend(HASHTAG_RE.findall(text))

    seen: dict[str, None] = {}
    for tag in raw:
        norm = normalize_tag(tag)
        if norm:
            seen.setdefault(norm, None)
    return tuple(seen)[:MAX_TAGS_PER_POST]


def parse_jetstream(message: str | bytes) -> PostEvent | None:
    """Return a PostEvent for a new post, or None for anything else."""
    data = json.loads(message)
    if not isinstance(data, dict) or data.get("kind") != "commit":
        return None
    commit = data.get("commit")
    if not isinstance(commit, dict):
        return None
    if commit.get("operation") != "create" or commit.get("collection") != POST_COLLECTION:
        return None
    did, rkey, time_us = data.get("did"), commit.get("rkey"), data.get("time_us")
    record = commit.get("record")
    if not (isinstance(did, str) and isinstance(rkey, str) and isinstance(time_us, int)):
        return None
    if not isinstance(record, dict):
        return None
    langs = record.get("langs") or []
    created = record.get("createdAt")
    return PostEvent(
        uri=f"at://{did}/{POST_COLLECTION}/{rkey}",
        did=did,
        seen_at=EPOCH + timedelta(microseconds=time_us),
        created_at=created if isinstance(created, str) and len(created) <= 64 else None,
        langs=tuple(x for x in langs if isinstance(x, str))[:3] if isinstance(langs, list) else (),
        hashtags=extract_hashtags(record),
    )


def jetstream_time_us(message: str | bytes) -> int | None:
    try:
        value = json.loads(message).get("time_us")
    except (ValueError, AttributeError):
        return None
    return value if isinstance(value, int) else None


def stream(url: str, cursor: int | None = None) -> Iterator[str]:
    """Yield raw Jetstream messages. `cursor` (time_us) resumes after a disconnect."""
    from websockets.sync.client import connect

    params = {"wantedCollections": POST_COLLECTION}
    if cursor is not None:
        params["cursor"] = str(cursor)
    with connect(f"{url}?{urlencode(params)}", open_timeout=15, max_size=2**21) as ws:
        for message in ws:
            yield message
