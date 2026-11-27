"""Bluesky's official trends list (app.bsky.unspecced.getTrends). No login is needed."""

from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlencode

from .events import TrendSnapshot

USER_AGENT = "bluesky-trendcollector/0.1 (+https://github.com/jungsterh/bluesky-trendcollector)"


def fetch_trends(url: str, limit: int = 25, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(
        f"{url}?{urlencode({'limit': limit})}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _parse_time(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def parse_trends(payload: dict, observed_at: datetime) -> list[TrendSnapshot]:
    out: list[TrendSnapshot] = []
    for item in payload.get("trends") or []:
        if not isinstance(item, dict):
            continue
        topic, name = item.get("topic"), item.get("displayName")
        count = item.get("postCount")
        if not isinstance(topic, str) or not topic or isinstance(count, bool) or not isinstance(count, int):
            continue
        link = item.get("link")
        if isinstance(link, str) and link.startswith("/"):
            link = "https://bsky.app" + link
        out.append(
            TrendSnapshot(
                topic=topic,
                display_name=name if isinstance(name, str) and name else topic,
                link=link if isinstance(link, str) else None,
                started_at=_parse_time(item.get("startedAt")),
                post_count=count,
                status=item.get("status") if isinstance(item.get("status"), str) else None,
                category=item.get("category") if isinstance(item.get("category"), str) else None,
                observed_at=observed_at,
            )
        )
    return out


def posts_per_hour(trend: TrendSnapshot, now: datetime) -> float:
    """Speed since the trend started. Works with one snapshot (no history needed)."""
    if trend.started_at is None:
        return 0.0
    hours = max((now - trend.started_at).total_seconds() / 3600, 1 / 60)
    return trend.post_count / hours


def rank_by_speed(trends: list[TrendSnapshot], now: datetime, limit: int = 10) -> list[tuple[TrendSnapshot, float]]:
    scored = [(t, posts_per_hour(t, now)) for t in trends]
    scored.sort(key=lambda pair: (pair[1], pair[0].post_count), reverse=True)
    return scored[:limit]
