import json
from datetime import datetime, timedelta, timezone

import pytest

from trendcollector.bsky_trends import parse_trends, posts_per_hour, rank_by_speed
from trendcollector.events import InvalidEvent, TrendSnapshot

NOW = datetime(2026, 11, 26, 21, 0, tzinfo=timezone.utc)

# Same shape as app.bsky.unspecced.getTrends.
PAYLOAD = {
    "trends": [
        {"topic": "thanksgiving", "displayName": "Thanksgiving", "link": "/profile/trending.bsky.app/feed/a1",
         "startedAt": "2026-11-26T09:00:00.000Z", "postCount": 24000, "status": "hot", "category": "other",
         "actors": []},
        {"topic": "macys parade", "displayName": "Macy's Parade", "link": "/profile/trending.bsky.app/feed/a2",
         "startedAt": "2026-11-26T20:00:00Z", "postCount": 6000, "category": "entertainment", "actors": []},
        {"topic": "lions", "displayName": "Lions", "link": "/profile/trending.bsky.app/feed/a3",
         "startedAt": "2026-11-26T19:30:00.000Z", "postCount": 9000, "status": "hot", "category": "sports"},
        {"topic": "", "displayName": "skipped: empty topic", "postCount": 5},
        {"topic": "nocount", "displayName": "skipped: no count"},
        "not an object",
    ]
}


def test_parse_trends():
    trends = parse_trends(PAYLOAD, NOW)
    assert [t.topic for t in trends] == ["thanksgiving", "macys parade", "lions"]
    first = trends[0]
    assert first.link == "https://bsky.app/profile/trending.bsky.app/feed/a1"
    assert first.started_at == datetime(2026, 11, 26, 9, tzinfo=timezone.utc)
    assert first.status == "hot" and trends[1].status is None
    assert all(t.observed_at == NOW for t in trends)


def test_rank_by_speed_prefers_fast_new_topics_over_big_old_ones():
    ranked = rank_by_speed(parse_trends(PAYLOAD, NOW), NOW)
    # lions: 9000 posts in 1.5 h; parade: 6000 in 1 h (same speed, fewer posts);
    # thanksgiving: 24000 in 12 h -> biggest, but slowest.
    assert [(t.topic, round(speed)) for t, speed in ranked] == [
        ("lions", 6000), ("macys parade", 6000), ("thanksgiving", 2000),
    ]


def test_posts_per_hour_edges():
    t = parse_trends(PAYLOAD, NOW)[0]
    assert posts_per_hour(t, NOW) == pytest.approx(2000)
    no_start = TrendSnapshot("x", "X", None, None, 100, None, None, NOW)
    assert posts_per_hour(no_start, NOW) == 0
    just_started = TrendSnapshot("y", "Y", None, NOW, 100, None, None, NOW)
    assert posts_per_hour(just_started, NOW) == pytest.approx(6000)  # floor of 1 minute


def test_snapshot_round_trip_and_validation():
    t = parse_trends(PAYLOAD, NOW)[0]
    assert TrendSnapshot.from_json(t.to_json()) == t
    bad = json.loads(t.to_json()) | {"post_count": -1}
    with pytest.raises(InvalidEvent, match="post_count"):
        TrendSnapshot.from_json(json.dumps(bad).encode())
    bad = json.loads(t.to_json()) | {"observed_at": None}
    with pytest.raises(InvalidEvent, match="observed_at"):
        TrendSnapshot.from_json(json.dumps(bad).encode())
