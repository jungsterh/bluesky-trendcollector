from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import skia

SERIES = "SHARDING 101"
HOOK_SECONDS = 3.5
TAKEAWAY_SECONDS = 5.0
OUTRO_SECONDS = 3.5

DrawFn = Callable[[skia.Canvas, float], None]


@dataclass
class Beat:
    caption: str          # on-screen explanation; *word* is highlighted
    draw: DrawFn          # draws the diagram for progress p in 0..1
    seconds: float = 6.5


@dataclass
class Reel:
    slug: str
    part: int
    title: str
    hook: str
    beats: list[Beat]
    takeaway: str
    description: str      # Instagram caption body
    hashtags: list[str] = field(default_factory=list)

    @property
    def marker(self) -> str:
        """Text in every caption; used to find which parts are already posted."""
        return f"{SERIES.title()} · Part {self.part}/8"

    def caption(self, next_title: str | None) -> str:
        parts = [f"{self.title} — {self.marker}", "", self.description.strip()]
        if next_title:
            parts += ["", f"Next: {next_title}. Follow so you don't miss it, and save this for your next design review."]
        parts += ["", " ".join(self.hashtags)]
        return "\n".join(parts)
