import json
from datetime import datetime, timezone

import pytest

from trendcollector.events import InvalidEvent, PostEvent
from trendcollector.jetstream import extract_hashtags, jetstream_time_us, normalize_tag, parse_jetstream


def jet(record=None, *, kind="commit", operation="create", collection="app.bsky.feed.post", time_us=1795726000123456):
    return json.dumps({
        "did": "did:plc:abc123",
        "time_us": time_us,
        "kind": kind,
        "commit": {
            "rev": "3m1", "operation": operation, "collection": collection, "rkey": "3m6xyz",
            "record": record if record is not None else {
                "$type": "app.bsky.feed.post",
                "text": "Happy #Thanksgiving everyone! #Food",
                "langs": ["en"],
                "createdAt": "2026-11-26T15:00:00.000Z",
                "facets": [
                    {"index": {"byteStart": 6, "byteEnd": 19},
                     "features": [{"$type": "app.bsky.richtext.facet#tag", "tag": "Thanksgiving"}]},
                ],
            },
            "cid": "bafyrei",
        },
    })


def test_parses_new_post():
    post = parse_jetstream(jet())
    assert post.uri == "at://did:plc:abc123/app.bsky.feed.post/3m6xyz"
    assert post.did == "did:plc:abc123"
    assert post.seen_at == datetime(2026, 11, 26, 20, 46, 40, 123456, tzinfo=timezone.utc)
    assert post.langs == ("en",)
    # facet tag + text tag, lowercased, no duplicates
    assert post.hashtags == ("thanksgiving", "food")


@pytest.mark.parametrize("kwargs", [
    {"kind": "identity"},
    {"kind": "account"},
    {"operation": "delete"},
    {"operation": "update"},
    {"collection": "app.bsky.feed.like"},
])
def test_ignores_other_events(kwargs):
    assert parse_jetstream(jet(**kwargs)) is None


def test_post_without_tags_has_empty_hashtags():
    assert parse_jetstream(jet({"text": "no tags here", "langs": ["en"]})).hashtags == ()


def test_bad_json_raises_value_error():
    with pytest.raises(ValueError):
        parse_jetstream("{not json")


def test_time_us():
    assert jetstream_time_us(jet()) == 1795726000123456
    assert jetstream_time_us("garbage") is None


@pytest.mark.parametrize("text, expected", [
    ("#one #Two", ("one", "two")),
    ("start #python, then #rust.", ("python", "rust")),
    ("(#inparens)", ("inparens",)),
    ("email a#b and url x.com/#frag", ()),
    ("#2026 is a number, #2026goals is not", ("2026goals",)),
    ("#日本語 and #Café", ("日本語", "café")),
    ("#ＦＵＬＬＷＩＤＴＨ", ("fullwidth",)),
])
def test_text_hashtags(text, expected):
    assert extract_hashtags({"text": text}) == expected


def test_tags_field_and_limit():
    record = {"text": "", "tags": [f"t{i}" for i in range(50)]}
    assert len(extract_hashtags(record)) == 20


def test_normalize_tag():
    assert normalize_tag("#Python") == "python"
    assert normalize_tag("x" * 65) is None
    assert normalize_tag("123") is None
    assert normalize_tag("don’t’") == "don’t"


def test_post_event_round_trip():
    post = parse_jetstream(jet())
    assert PostEvent.from_json(post.to_json()) == post


@pytest.mark.parametrize("change, message", [
    ({"uri": "http://x"}, "at://"),
    ({"did": "plc:abc"}, "did:"),
    ({"hashtags": []}, "hashtags"),
    ({"hashtags": ["ok", ""]}, "invalid"),
    ({"seen_at": "2026-11-26T10:00:00"}, "time zone"),
    ({"langs": "en"}, "langs"),
])
def test_post_event_validation(change, message):
    data = json.loads(parse_jetstream(jet()).to_json()) | change
    with pytest.raises(InvalidEvent, match=message):
        PostEvent.from_json(json.dumps(data).encode())
