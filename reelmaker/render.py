"""Turn a Reel into frames and an MP4 that meets Instagram's Reels specs.

Output: 1080x1920 (9:16), 30 fps constant, H.264 High, yuv420p, closed GOP,
moov atom at the front (+faststart), AAC-LC 48 kHz stereo 192 kb/s.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import skia

from . import draw as d
from .audio import SR, soundtrack
from .draw import C, H, W
from .model import HOOK_SECONDS, OUTRO_SECONDS, SERIES, TAKEAWAY_SECONDS, Reel

FPS = 30
FADE = 0.28


@dataclass
class Segment:
    kind: str        # hook | beat | takeaway | outro
    start: float
    seconds: float
    index: int = -1  # beat index for kind == "beat"


def segments(reel: Reel) -> list[Segment]:
    out, t = [Segment("hook", 0.0, HOOK_SECONDS)], HOOK_SECONDS
    for i, beat in enumerate(reel.beats):
        out.append(Segment("beat", t, beat.seconds, i))
        t += beat.seconds
    out.append(Segment("takeaway", t, TAKEAWAY_SECONDS))
    t += TAKEAWAY_SECONDS
    out.append(Segment("outro", t, OUTRO_SECONDS))
    return out


def duration(reel: Reel) -> float:
    s = segments(reel)[-1]
    return s.start + s.seconds


@lru_cache(maxsize=1)
def _background() -> skia.Image:
    surface = skia.Surface(W, H)
    c = surface.getCanvas()
    shader = skia.GradientShader.MakeLinear(
        [skia.Point(0, 0), skia.Point(0, H)], [d.rgb("#0E1530"), d.rgb("#080B16")]
    )
    c.drawPaint(skia.Paint(Shader=shader))
    glow = skia.GradientShader.MakeRadial(
        skia.Point(W * 0.85, H * 0.18), 700, [skia.ColorSetARGB(60, 79, 140, 255), skia.ColorSetARGB(0, 79, 140, 255)]
    )
    c.drawPaint(skia.Paint(Shader=glow))
    dot = d.paint(C.TEXT, 0.05)
    for y in range(0, H, 48):
        for x in range(0, W, 48):
            c.drawCircle(x + 24, y + 24, 1.6, dot)
    return surface.makeImageSnapshot()


def _header(c: skia.Canvas, reel: Reel, segs: list[Segment], t: float) -> None:
    # Story-style progress bar, one piece per segment.
    boxes = d.row(len(segs), 92, 8, gap=8)
    for b, s in zip(boxes, segs):
        d.rrect(c, b, 4, fill=C.LINE)
        done = d.clamp((t - s.start) / s.seconds)
        if done > 0:
            d.rrect(c, d.Box(b.x, b.y, max(8, b.w * done), b.h), 4, fill=C.TEXT, alpha=0.9)
    d.text(c, f"{SERIES}  ·  PART {reel.part}/8", d.MARGIN, 190, d.font("mono", 30), C.ACCENT)
    d.text_block(c, reel.title, d.MARGIN, 220, d.CONTENT_W, _title_font(reel.title), C.TEXT, line_h=1.08)


@lru_cache(maxsize=None)
def _title_font(title: str) -> skia.Font:
    """Largest size whose wrapped title ends above the diagram area."""
    for size in (68, 62, 56, 52, 48):
        f = d.font("black", size)
        if 220 + d.block_height(title, f, d.CONTENT_W, 1.08) <= d.DIAGRAM_TOP - 30:
            return f
    return d.font("black", 44)


def _hook(c: skia.Canvas, reel: Reel, p: float) -> None:
    a = d.seg(p, 0.0, 0.25)
    f = d.font("black", 84)
    h = d.block_height(reel.hook, f, d.CONTENT_W, 1.12)
    y = (d.DIAGRAM_TOP + d.DIAGRAM_BOTTOM) / 2 - h / 2 + (1 - a) * 40
    d.text_block(c, reel.hook, d.MARGIN, y, d.CONTENT_W, f, C.TEXT, a, line_h=1.12, hl_color=C.WARN)
    d.label(c, "watch till the end  ↓", W / 2, d.CAPTION_TOP + 120, C.MUTED, 34, a * d.seg(p, 0.4, 0.7))


def _takeaway(c: skia.Canvas, reel: Reel, p: float) -> None:
    a = d.seg(p, 0.0, 0.25)
    f = d.font("bold", 64)
    h = d.block_height(reel.takeaway, f, d.CONTENT_W - 100, 1.18)
    box = d.Box(d.MARGIN, 640 - 20 * (1 - a), d.CONTENT_W, h + 200)
    d.rrect(c, box, 32, fill=C.PANEL, stroke=C.GOOD, sw=4, alpha=a)
    d.text(c, "RULE OF THUMB", box.x + 50, box.y + 80, d.font("mono", 32), C.GOOD, a)
    d.text_block(c, reel.takeaway, box.x + 50, box.y + 120, box.w - 100, f, C.TEXT, a, line_h=1.18, hl_color=C.GOOD)


def _outro(c: skia.Canvas, reel: Reel, p: float, next_title: str | None) -> None:
    a = d.seg(p, 0.0, 0.25)
    y = 640
    if next_title:
        d.text(c, f"NEXT · PART {reel.part + 1}/8", W / 2, y, d.font("mono", 34), C.ACCENT, a, "center")
        d.text_block(c, next_title, d.MARGIN, y + 40, d.CONTENT_W, d.font("black", 76), C.TEXT, a, "center", 1.1)
        d.label(c, "Follow so you don't miss it", W / 2, y + 420, C.TEXT, 46, a * d.seg(p, 0.2, 0.5), kind="bold")
    else:
        d.text(c, "SERIES COMPLETE", W / 2, y, d.font("mono", 34), C.GOOD, a, "center")
        d.text_block(c, "Which part should get a deep dive?", d.MARGIN, y + 40, d.CONTENT_W,
                     d.font("black", 76), C.TEXT, a, "center", 1.1)
        d.label(c, "Tell me in the comments", W / 2, y + 420, C.TEXT, 46, a * d.seg(p, 0.2, 0.5), kind="bold")
    d.label(c, "Save it for your next design review", W / 2, y + 490, C.MUTED, 38, a * d.seg(p, 0.3, 0.6))


def draw_frame(c: skia.Canvas, reel: Reel, t: float, next_title: str | None = None,
               segs: list[Segment] | None = None) -> None:
    segs = segs or segments(reel)
    c.drawImage(_background(), 0, 0)
    seg = next((s for s in segs if s.start <= t < s.start + s.seconds), segs[-1])
    p = d.clamp((t - seg.start) / seg.seconds)

    if seg.kind == "hook":
        _hook(c, reel, p)
    elif seg.kind == "beat":
        beat = reel.beats[seg.index]
        c.save()
        beat.draw(c, p)
        c.restore()
        a = d.seg(p, 0.02, 0.12)
        d.text_block(c, beat.caption, d.MARGIN, d.CAPTION_TOP + (1 - a) * 24, d.CAPTION_W,
                     d.font("semi", 50), C.TEXT, a, line_h=1.24)
    elif seg.kind == "takeaway":
        _takeaway(c, reel, p)
    else:
        _outro(c, reel, p, next_title)

    # Quick fade from background at each section start.
    local = t - seg.start
    if local < FADE and seg.start > 0:
        c.drawImageRect(_background(), skia.Rect.MakeXYWH(0, 400, W, H - 400),
                        skia.Rect.MakeXYWH(0, 400, W, H - 400),
                        skia.SamplingOptions(), d.paint(C.BG, 1 - local / FADE))
    _header(c, reel, segs, t)


def frame_rgb(reel: Reel, t: float, next_title: str | None = None, surface: skia.Surface | None = None) -> np.ndarray:
    surface = surface or skia.Surface(W, H)
    draw_frame(surface.getCanvas(), reel, t, next_title)
    rgba = surface.makeImageSnapshot().toarray(colorType=skia.ColorType.kRGBA_8888_ColorType)
    return np.ascontiguousarray(rgba[:, :, :3])


def render(reel: Reel, out: Path, next_title: str | None = None, fps: int = FPS, logger=None) -> Path:
    from moviepy import VideoClip
    from moviepy.audio.AudioClip import AudioArrayClip

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    segs = segments(reel)
    total = duration(reel)
    surface = skia.Surface(W, H)

    def make_frame(t: float) -> np.ndarray:
        draw_frame(surface.getCanvas(), reel, min(t, total - 1e-6), next_title, segs)
        rgba = surface.makeImageSnapshot().toarray(colorType=skia.ColorType.kRGBA_8888_ColorType)
        return np.ascontiguousarray(rgba[:, :, :3])

    audio = AudioArrayClip(soundtrack(total, [s.start for s in segs[1:]]), fps=SR)
    clip = VideoClip(make_frame, duration=total).with_audio(audio)
    clip.write_videofile(
        str(out),
        fps=fps,
        codec="libx264",
        preset="veryfast",
        audio_codec="aac",
        audio_fps=SR,
        audio_bitrate="192k",
        ffmpeg_params=["-pix_fmt", "yuv420p", "-profile:v", "high", "-crf", "20",
                       "-maxrate", "8M", "-bufsize", "16M", "-g", str(fps * 2),
                       "-ac", "2", "-movflags", "+faststart"],
        logger=logger,
    )
    return out


def contact_sheet(reel: Reel, out: Path, next_title: str | None = None, scale: float = 0.3) -> Path:
    """One small frame from the middle (70%) of each segment, side by side."""
    segs = segments(reel)
    tw, th = int(W * scale), int(H * scale)
    cols = 4
    rows = -(-len(segs) // cols)
    sheet = skia.Surface(cols * tw + (cols + 1) * 12, rows * th + (rows + 1) * 12)
    sc = sheet.getCanvas()
    sc.clear(C.BG)
    frame = skia.Surface(W, H)
    for i, s in enumerate(segs):
        draw_frame(frame.getCanvas(), reel, s.start + s.seconds * 0.7, next_title, segs)
        x, y = 12 + (i % cols) * (tw + 12), 12 + (i // cols) * (th + 12)
        sc.drawImageRect(frame.makeImageSnapshot(), skia.Rect.MakeXYWH(x, y, tw, th),
                         skia.SamplingOptions(skia.FilterMode.kLinear))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.makeImageSnapshot().save(str(out), skia.kPNG)
    return out
