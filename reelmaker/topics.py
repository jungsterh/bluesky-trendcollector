"""The Sharding 101 series, in posting order."""

from __future__ import annotations

from .model import Reel
from .topics_1 import REELS as _FIRST
from .topics_2 import REELS as _SECOND

SERIES: list[Reel] = _FIRST + _SECOND


def by_slug(slug: str) -> Reel:
    for reel in SERIES:
        if reel.slug == slug:
            return reel
    raise KeyError(f"unknown reel {slug!r}; known: {', '.join(r.slug for r in SERIES)}")


def next_title(reel: Reel) -> str | None:
    i = SERIES.index(reel)
    return SERIES[i + 1].title if i + 1 < len(SERIES) else None


def caption(reel: Reel) -> str:
    return reel.caption(next_title(reel))
