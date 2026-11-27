"""Show the top fast-rising Bluesky topics.

Usage:
    python -m trendcollector.top               # from PostgreSQL (needs collected data)
    python -m trendcollector.top --live        # straight from Bluesky, no Kafka or DB
    python -m trendcollector.top --recent 30m --baseline 3h --min-authors 5 --limit 10
"""

from __future__ import annotations

import argparse
import re
from datetime import datetime, timedelta, timezone

from .bsky_trends import fetch_trends, parse_trends, rank_by_speed
from .config import Settings
from .db import connect

_UNITS = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days"}


def duration(text: str) -> timedelta:
    m = re.fullmatch(r"(\d+)([smhd])", text.strip())
    if not m:
        raise argparse.ArgumentTypeError("use a number + s/m/h/d, e.g. 30m or 3h")
    return timedelta(**{_UNITS[m.group(2)]: int(m.group(1))})


def fmt(td: timedelta) -> str:
    minutes = int(td.total_seconds() // 60)
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest}m"
    return f"{hours}h" if not rest else f"{hours}h{rest:02d}m"


def table(headers: list[str], rows: list[tuple]) -> str:
    cells = [headers] + [["" if v is None else str(v) for v in row] for row in rows]
    widths = [max(len(r[i]) for r in cells) for i in range(len(headers))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in cells]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)


def live(settings: Settings, limit: int) -> str:
    now = datetime.now(timezone.utc)
    trends = parse_trends(fetch_trends(settings.trends_url, limit=25), now)
    rows = []
    for i, (t, speed) in enumerate(rank_by_speed(trends, now, limit), 1):
        age_h = (now - t.started_at).total_seconds() / 3600 if t.started_at else None
        rows.append((i, t.display_name, t.status or "", t.category or "", t.post_count,
                     f"{age_h:.1f}h" if age_h is not None else "?", f"{speed:,.0f}"))
    return (
        f"Bluesky official trends, ranked by posts per hour since start ({now:%Y-%m-%d %H:%M} UTC)\n"
        + table(["#", "topic", "status", "category", "posts", "age", "posts/h"], rows)
    )


def from_db(settings: Settings, args) -> str:
    out = []
    with connect(settings.database_url) as conn:
        span = conn.execute("SELECT min(seen_at), max(seen_at) FROM post_hashtags").fetchone()
        rows = conn.execute(
            "SELECT * FROM rising_hashtags(now(), %s, %s, %s, %s)",
            (args.recent, args.baseline, args.min_authors, args.limit),
        ).fetchall()
        out.append(f"Rising hashtags: last {fmt(args.recent)} vs. the {fmt(args.baseline)} before")
        if span[0] and span[1] - span[0] < args.recent + args.baseline:
            out.append(f"  note: only {fmt(span[1] - span[0])} of data; the baseline is not complete yet")
        out.append(table(["tag", "recent", "authors", "baseline", "expected", "growth"],
                         [(f"#{r[0]}",) + tuple(r[1:]) for r in rows]))

        rows = conn.execute(
            "SELECT topic, display_name, status, post_count, gained, gained_per_hour "
            "FROM rising_official_trends(now(), %s, %s)",
            (args.baseline if args.baseline < timedelta(hours=1) else timedelta(hours=1), args.limit),
        ).fetchall()
        out.append("\nOfficial Bluesky trends gaining posts fastest (last hour)")
        out.append(table(["topic", "name", "status", "posts", "gained", "gained/h"], rows))
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Top fast-rising Bluesky topics")
    parser.add_argument("--live", action="store_true", help="ask Bluesky directly (no DB)")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--recent", type=duration, default=timedelta(minutes=30))
    parser.add_argument("--baseline", type=duration, default=timedelta(hours=3))
    parser.add_argument("--min-authors", type=int, default=5)
    args = parser.parse_args()
    settings = Settings.from_env()
    print(live(settings, args.limit) if args.live else from_db(settings, args))


if __name__ == "__main__":
    main()
