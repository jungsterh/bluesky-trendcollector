"""The PostgreSQL ranking functions, on synthetic data with a fixed clock."""

from datetime import datetime, timedelta, timezone

from trendcollector.repository import Repository
from trendcollector.source import Record

from .conftest import make_post, make_trend

T = datetime(2026, 11, 26, 21, 0, tzinfo=timezone.utc)
REC = Record("bsky.posts", 0, 0, None, None)


def add_posts(repo, tag, n, start, end, authors):
    """n posts with `tag`, spread evenly over [start, end), cycling over `authors` accounts."""
    step = (end - start) / n
    for i in range(n):
        repo.store_post(make_post((tag,), did=f"did:plc:{tag}{i % authors}", seen_at=start + step * i), REC)


def rising(conn, **kw):
    params = {"p_as_of": T, "p_recent": timedelta(minutes=30), "p_baseline": timedelta(hours=3),
              "p_min_authors": 5, "p_limit": 10} | kw
    return conn.execute(
        "SELECT * FROM rising_hashtags(%(p_as_of)s, %(p_recent)s, %(p_baseline)s, %(p_min_authors)s, %(p_limit)s)",
        params,
    ).fetchall()


def test_rising_hashtags_ranks_spikes_over_steady_volume(conn):
    repo = Repository(conn)
    recent_start, base_start = T - timedelta(minutes=30), T - timedelta(hours=3, minutes=30)
    # Big but flat: 6 per 30 min all the time.
    add_posts(repo, "news", 36, base_start, recent_start, authors=20)
    add_posts(repo, "news", 6, recent_start, T, authors=6)
    # Small before, big now: the spike.
    add_posts(repo, "parade", 2, base_start, recent_start, authors=2)
    add_posts(repo, "parade", 30, recent_start, T, authors=12)
    # New tag: nothing before.
    add_posts(repo, "lions", 8, recent_start, T, authors=6)
    # One account flooding: removed by min_authors.
    add_posts(repo, "buymycoin", 50, recent_start, T, authors=1)
    # Outside both windows: ignored.
    add_posts(repo, "parade", 100, T - timedelta(hours=10), T - timedelta(hours=5), authors=50)
    add_posts(repo, "parade", 100, T + timedelta(minutes=1), T + timedelta(minutes=5), authors=50)

    rows = rising(conn)

    assert [r[0] for r in rows] == ["parade", "lions", "news"]
    parade = rows[0]
    assert parade[1:4] == (30, 12, 2)
    assert float(parade[4]) == round(2 * 30 / 180, 2)  # expected = 2 * (30 min / 180 min)
    assert float(parade[5]) == round(31 / (2 / 6 + 1), 2)
    assert float(rows[2][5]) == 1.0  # news: 7 / 7


def test_rising_hashtags_limit_and_min_authors(conn):
    repo = Repository(conn)
    for i in range(15):
        add_posts(repo, f"tag{i:02d}", 5 + i, T - timedelta(minutes=20), T, authors=5)
    assert len(rising(conn)) == 10
    assert rising(conn, p_min_authors=6) == []


def test_rising_official_trends(conn):
    repo = Repository(conn)
    polls = [T - timedelta(minutes=m) for m in (90, 60, 30, 0)]
    counts = {
        "thanksgiving": [20000, 21000, 22000, 23000],  # +2000 in the last hour
        "lions":        [None, 1000, 4000, 8000],      # +7000
        "parade":       [None, None, None, 500],       # one poll only: no growth yet
        "oldnews":      [9000, 9500, None, None],      # not in the latest poll
    }
    for i, at in enumerate(polls):
        for topic, values in counts.items():
            if values[i] is not None:
                repo.store_trend(make_trend(topic, values[i], observed_at=at), REC)

    rows = conn.execute(
        "SELECT topic, post_count, earlier_post_count, gained, gained_per_hour "
        "FROM rising_official_trends(%s, interval '1 hour', 10)", (T,)
    ).fetchall()

    assert [(r[0], r[3]) for r in rows] == [("lions", 7000), ("thanksgiving", 2000)]
    assert float(rows[0][4]) == 7000.0
