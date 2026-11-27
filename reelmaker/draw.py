"""Small drawing toolkit on top of skia-python for 1080x1920 frames."""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import skia

W, H = 1080, 1920
FONT_DIR = Path(__file__).resolve().parent / "fonts"

# Layout (keeps clear of Instagram's own UI at the top, bottom and right edge)
MARGIN = 80
CONTENT_W = W - 2 * MARGIN          # 920
DIAGRAM_TOP, DIAGRAM_BOTTOM = 430, 1250
CAPTION_TOP = 1330
CAPTION_W = 840


def rgb(hex_color: str) -> int:
    h = hex_color.lstrip("#")
    return skia.ColorSetRGB(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


class C:
    BG = rgb("#0B1020")
    PANEL = rgb("#151C30")
    PANEL_2 = rgb("#1D2640")
    LINE = rgb("#2A3555")
    TEXT = rgb("#EEF1F7")
    MUTED = rgb("#8D97AE")
    ACCENT = rgb("#4F8CFF")
    GOOD = rgb("#2BD69B")
    BAD = rgb("#FF5C6C")
    WARN = rgb("#FFB547")
    PURPLE = rgb("#A57BFF")
    CYAN = rgb("#38D2F0")
    PINK = rgb("#FF7AC6")

    PALETTE = [ACCENT, GOOD, WARN, PURPLE, CYAN, PINK, BAD]


FONT_FILES = {
    "black": "FiraSans-Black.ttf",
    "bold": "FiraSans-Bold.ttf",
    "semi": "FiraSans-SemiBold.ttf",
    "reg": "FiraSans-Regular.ttf",
    "mono": "DejaVuSansMono-Bold.ttf",
}


@lru_cache(maxsize=None)
def _typeface(kind: str) -> skia.Typeface:
    tf = skia.Typeface.MakeFromFile(str(FONT_DIR / FONT_FILES[kind]))
    if tf is None:
        raise RuntimeError(f"cannot load font {FONT_FILES[kind]}")
    return tf


@lru_cache(maxsize=None)
def font(kind: str, size: float) -> skia.Font:
    f = skia.Font(_typeface(kind), size)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    f.setSubpixel(True)
    return f


# ---------------------------------------------------------------- easing
def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def ease(p: float) -> float:
    p = clamp(p)
    return 4 * p**3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2


def seg(p: float, start: float, end: float) -> float:
    """Eased progress of the part of the beat between start and end (0..1)."""
    if end <= start:
        return 1.0 if p >= end else 0.0
    return ease((p - start) / (end - start))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def mix(c1: int, c2: int, t: float) -> int:
    t = clamp(t)
    return skia.ColorSetRGB(
        round(lerp(skia.ColorGetR(c1), skia.ColorGetR(c2), t)),
        round(lerp(skia.ColorGetG(c1), skia.ColorGetG(c2), t)),
        round(lerp(skia.ColorGetB(c1), skia.ColorGetB(c2), t)),
    )


def load_color(load: float) -> int:
    """Green -> amber -> red as load goes 0 -> 1."""
    return mix(C.GOOD, C.WARN, load / 0.6) if load < 0.6 else mix(C.WARN, C.BAD, (load - 0.6) / 0.4)


# ---------------------------------------------------------------- paints
def paint(color: int, alpha: float = 1.0, stroke: float | None = None) -> skia.Paint:
    p = skia.Paint(AntiAlias=True, Color=color)
    p.setAlphaf(clamp(alpha))
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeCap(skia.Paint.kRound_Cap)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


# ---------------------------------------------------------------- shapes
@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def right(self) -> float:
        return self.x + self.w

    def rect(self) -> skia.Rect:
        return skia.Rect.MakeXYWH(self.x, self.y, self.w, self.h)


def rrect(c: skia.Canvas, b: Box, r: float = 22, fill: int | None = None, stroke: int | None = None,
          sw: float = 3, alpha: float = 1.0) -> None:
    rr = skia.RRect.MakeRectXY(b.rect(), r, r)
    if fill is not None:
        c.drawRRect(rr, paint(fill, alpha))
    if stroke is not None:
        c.drawRRect(rr, paint(stroke, alpha, stroke=sw))


def circle(c: skia.Canvas, x: float, y: float, r: float, color: int, alpha: float = 1.0) -> None:
    c.drawCircle(x, y, r, paint(color, alpha))


def line(c: skia.Canvas, x1, y1, x2, y2, color: int, width: float = 4, alpha: float = 1.0,
         dashed: bool = False) -> None:
    p = paint(color, alpha, stroke=width)
    if dashed:
        p.setPathEffect(skia.DashPathEffect.Make([14, 12], 0))
    c.drawLine(x1, y1, x2, y2, p)


def arrow(c: skia.Canvas, x1, y1, x2, y2, color: int, p: float = 1.0, width: float = 5,
          head: float = 20, alpha: float = 1.0, dashed: bool = False) -> None:
    """Arrow drawn from (x1,y1) towards (x2,y2); p in 0..1 grows it."""
    p = clamp(p)
    if p <= 0.001 or alpha <= 0:
        return
    ex, ey = lerp(x1, x2, p), lerp(y1, y2, p)
    ang = math.atan2(ey - y1, ex - x1)
    sx, sy = ex - math.cos(ang) * head * 0.6, ey - math.sin(ang) * head * 0.6
    line(c, x1, y1, sx, sy, color, width, alpha, dashed)
    path = skia.Path()
    path.moveTo(ex, ey)
    path.lineTo(ex - head * math.cos(ang - 0.45), ey - head * math.sin(ang - 0.45))
    path.lineTo(ex - head * math.cos(ang + 0.45), ey - head * math.sin(ang + 0.45))
    path.close()
    c.drawPath(path, paint(color, alpha))


# ---------------------------------------------------------------- text
def text_width(s: str, f: skia.Font) -> float:
    return f.measureText(s)


def text(c: skia.Canvas, s: str, x: float, y: float, f: skia.Font, color: int = C.TEXT,
         alpha: float = 1.0, align: str = "left") -> float:
    """Draw one line; y is the baseline. Returns the width."""
    w = f.measureText(s)
    if align == "center":
        x -= w / 2
    elif align == "right":
        x -= w
    c.drawString(s, x, y, f, paint(color, alpha))
    return w


def _tokens(s: str) -> list[list[tuple[str, bool]]]:
    """Split into words; each word is a list of (text, highlighted) pieces.
    Each '*' toggles highlighting, so '*created_at*.' highlights only created_at."""
    words, hl = [], False
    for raw in s.split():
        pieces, buf = [], ""
        for ch in raw:
            if ch == "*":
                if buf:
                    pieces.append((buf, hl))
                    buf = ""
                hl = not hl
            else:
                buf += ch
        if buf:
            pieces.append((buf, hl))
        if pieces:
            words.append(pieces)
    return words


def _word_w(word: list[tuple[str, bool]], f: skia.Font) -> float:
    return sum(f.measureText(t) for t, _ in word)


def wrap(s: str, f: skia.Font, width: float) -> list[list[list[tuple[str, bool]]]]:
    lines, cur, cur_w = [], [], 0.0
    space = f.measureText(" ")
    for word in _tokens(s):
        ww = _word_w(word, f)
        if cur and cur_w + space + ww > width:
            lines.append(cur)
            cur, cur_w = [], 0.0
        cur_w += (space if cur else 0) + ww
        cur.append(word)
    if cur:
        lines.append(cur)
    return lines


def text_block(c: skia.Canvas, s: str, x: float, y: float, width: float, f: skia.Font,
               color: int = C.TEXT, alpha: float = 1.0, align: str = "left", line_h: float = 1.22,
               hl_color: int = C.ACCENT) -> float:
    """Draw wrapped text. y is the top. *words* are drawn in hl_color. Returns the bottom y."""
    size = f.getSize()
    space = f.measureText(" ")
    baseline = y + size * 0.92
    for ln in wrap(s, f, width):
        total = sum(_word_w(w, f) for w in ln) + space * (len(ln) - 1)
        cx = x + (width - total) / 2 if align == "center" else x
        for word in ln:
            for piece, hl in word:
                c.drawString(piece, cx, baseline, f, paint(hl_color if hl else color, alpha))
                cx += f.measureText(piece)
            cx += space
        baseline += size * line_h
    return baseline - size * line_h + size * 0.3


def block_height(s: str, f: skia.Font, width: float, line_h: float = 1.22) -> float:
    n = len(wrap(s, f, width))
    return f.getSize() * (line_h * (n - 1) + 1.2)


# ---------------------------------------------------------------- components
def chip(c: skia.Canvas, cx: float, cy: float, label: str, color: int, alpha: float = 1.0,
         size: float = 30, text_color: int = C.BG, outline: bool = False) -> Box:
    f = font("mono", size)
    w = f.measureText(label) + size * 1.1
    h = size * 1.75
    b = Box(cx - w / 2, cy - h / 2, w, h)
    if outline:
        rrect(c, b, h / 2, fill=C.PANEL, stroke=color, sw=3, alpha=alpha)
        text(c, label, cx, cy + size * 0.36, f, color, alpha, "center")
    else:
        rrect(c, b, h / 2, fill=color, alpha=alpha)
        text(c, label, cx, cy + size * 0.36, f, text_color, alpha, "center")
    return b


def node(c: skia.Canvas, b: Box, label: str, *, load: float | None = None, color: int = C.ACCENT,
         alpha: float = 1.0, hot: float = 0.0, sub: str | None = None, label_size: float = 30) -> None:
    """A server / shard box with a label and an optional load bar."""
    glow = clamp(hot)
    if glow > 0:
        for i, a in ((18, 0.10), (10, 0.18)):
            rrect(c, Box(b.x - i, b.y - i, b.w + 2 * i, b.h + 2 * i), 30 + i, fill=C.BAD, alpha=alpha * a * glow)
    rrect(c, b, 22, fill=C.PANEL, stroke=mix(color, C.BAD, glow), sw=4, alpha=alpha)
    text(c, label, b.cx, b.y + 46, font("mono", label_size), mix(C.MUTED, C.TEXT, 0.4), alpha, "center")
    if sub:
        text(c, sub, b.cx, b.y + 46 + label_size * 1.25, font("semi", label_size * 0.85), C.MUTED, alpha, "center")
    if load is not None:
        bar = Box(b.x + 20, b.bottom - 40, b.w - 40, 18)
        rrect(c, bar, 9, fill=C.PANEL_2, alpha=alpha)
        if load > 0:
            rrect(c, Box(bar.x, bar.y, max(18, bar.w * clamp(load)), bar.h), 9, fill=load_color(load), alpha=alpha)


def row(n: int, y: float, h: float, gap: float = 24, width: float = CONTENT_W, x0: float = MARGIN) -> list[Box]:
    w = (width - gap * (n - 1)) / n
    return [Box(x0 + i * (w + gap), y, w, h) for i in range(n)]


def bars(c: skia.Canvas, boxes: list[Box], values: list[float], *, alpha: float = 1.0,
         colors: list[int] | None = None, max_h: float | None = None, labels: list[str] | None = None) -> None:
    """Vertical bars that grow up from the bottom of each box."""
    for i, (b, v) in enumerate(zip(boxes, values)):
        mh = max_h or b.h
        h = mh * clamp(v)
        col = colors[i] if colors else load_color(v)
        rrect(c, Box(b.x, b.bottom - mh, b.w, mh), 16, fill=C.PANEL, alpha=alpha)
        if h > 2:
            rrect(c, Box(b.x, b.bottom - h, b.w, h), 16, fill=col, alpha=alpha)
        if labels:
            text(c, labels[i], b.cx, b.bottom + 44, font("mono", 26), C.MUTED, alpha, "center")


def panel(c: skia.Canvas, b: Box, title: str | None = None, alpha: float = 1.0, color: int = C.LINE) -> None:
    rrect(c, b, 24, fill=C.PANEL, stroke=color, sw=3, alpha=alpha)
    if title:
        text(c, title, b.x + 28, b.y + 48, font("mono", 26), C.MUTED, alpha)


def table(c: skia.Canvas, b: Box, header: list[str], rows: list[list[str]], *, alpha: float = 1.0,
          size: float = 28, highlight: set[int] | None = None, hl_color: int = C.ACCENT,
          shown: float = 1.0) -> None:
    """Simple mono table inside a panel. `shown` reveals rows progressively (0..1)."""
    rrect(c, b, 20, fill=C.PANEL, stroke=C.LINE, sw=3, alpha=alpha)
    f = font("mono", size)
    cols = len(header)
    cw = (b.w - 40) / cols
    y = b.y + size * 1.7
    for j, h in enumerate(header):
        text(c, h, b.x + 20 + j * cw, y, f, C.MUTED, alpha)
    line(c, b.x + 16, y + size * 0.6, b.right - 16, y + size * 0.6, C.LINE, 2, alpha)
    visible = rows[: math.ceil(len(rows) * clamp(shown))] if shown < 1 else rows
    for i, r in enumerate(visible):
        y += size * 1.6
        col = hl_color if highlight and i in highlight else C.TEXT
        for j, v in enumerate(r):
            text(c, v, b.x + 20 + j * cw, y, f, col, alpha)


def moving_dot(c: skia.Canvas, x1, y1, x2, y2, t: float, color: int, r: float = 14, alpha: float = 1.0) -> None:
    t = clamp(t)
    if 0 < t < 1:
        circle(c, lerp(x1, x2, ease(t)), lerp(y1, y2, ease(t)), r, color, alpha)


def check(c: skia.Canvas, x: float, y: float, s: float, color: int = C.GOOD, alpha: float = 1.0) -> None:
    """Check mark centred on (x, y), size s."""
    path = skia.Path()
    path.moveTo(x - s * 0.45, y)
    path.lineTo(x - s * 0.12, y + s * 0.33)
    path.lineTo(x + s * 0.48, y - s * 0.35)
    c.drawPath(path, paint(color, alpha, stroke=s * 0.16))


def cross(c: skia.Canvas, x: float, y: float, s: float, color: int = C.BAD, alpha: float = 1.0) -> None:
    line(c, x - s * 0.38, y - s * 0.38, x + s * 0.38, y + s * 0.38, color, s * 0.16, alpha)
    line(c, x + s * 0.38, y - s * 0.38, x - s * 0.38, y + s * 0.38, color, s * 0.16, alpha)


def flow(p: float, n_targets: int, start: float = 0.08, step: float = 0.05, travel: float = 0.16):
    """Staggered travel: yields (index, q) where q<0 not started, 0..1 moving, >=1 arrived."""
    for k in range(n_targets):
        yield k, (p - (start + k * step)) / travel


def label(c: skia.Canvas, s: str, x: float, y: float, color: int = C.MUTED, size: float = 30,
          alpha: float = 1.0, align: str = "center", kind: str = "semi") -> float:
    return text(c, s, x, y, font(kind, size), color, alpha, align)
