"""Parts 5-8: sequence contention, micro-batching, cross-shard mapping, denormalization."""

from __future__ import annotations

import math

import skia

from . import draw as d
from .draw import Box, C
from .model import Beat, Reel
from .topics_1 import COMMON_TAGS


# =========================================================== 5. Sequence counter contention
def s_counter(c, p):
    a = d.seg(p, 0, 0.12)
    ctr = Box(370, 700, 340, 240)
    writers = [(150, 560), (150, 820), (150, 1080), (930, 560), (930, 820), (930, 1080)]
    arrived = 0
    for k, q in d.flow(p, 12, start=0.12, step=0.06, travel=0.12):
        wx, wy = writers[k % 6]
        if q >= 1:
            arrived += 1
        elif q > 0:
            d.moving_dot(c, wx, wy, ctr.cx, ctr.cy, q, C.WARN, 14)
    d.node(c, ctr, "counter", alpha=a, color=C.WARN)
    d.label(c, f"{1041 + arrived}", ctr.cx, ctr.y + 165, C.TEXT, 76, a, kind="black")
    d.label(c, "next_id", ctr.cx, ctr.y + 210, C.MUTED, 28, a)
    for i, (x, y) in enumerate(writers):
        d.chip(c, x, y, f"writer {i + 1}", C.ACCENT, a, size=24)


def s_queue(c, p):
    a = d.seg(p, 0, 0.12)
    heat = d.seg(p, 0.2, 0.7)
    ctr = Box(390, 470, 300, 200)
    d.node(c, ctr, "counter", alpha=a, hot=heat, color=C.WARN)
    d.label(c, "LOCK", ctr.cx, ctr.y + 140, C.BAD, 52, a, kind="black")
    n = int(2 + 22 * d.seg(p, 0.1, 0.8))
    for i in range(n):
        col, rw = i % 6, i // 6
        x = 240 + col * 120
        y = 760 + rw * 100
        d.circle(c, x, y, 26, C.ACCENT, a)
        d.label(c, f"w{i + 1}", x, y + 9, C.BG, 22, a, kind="bold")
    d.arrow(c, 540, 745, 540, ctr.bottom + 10, C.MUTED, a, 4, 16)
    d.label(c, f"waiting: {n} writes", 540, 1230, C.BAD, 40, a, kind="bold")


def s_blocks(c, p):
    a = d.seg(p, 0, 0.12)
    alloc = Box(340, 470, 400, 160)
    d.node(c, alloc, "ID allocator", alpha=a, color=C.WARN)
    d.label(c, "1 call per 1,000 IDs", alloc.cx, alloc.y + 112, C.MUTED, 28, a)
    servers = d.row(3, 860, 300)
    blocks = ["1–1000", "1001–2000", "2001–3000"]
    for i, b in enumerate(servers):
        d.node(c, b, f"server {'ABC'[i]}", alpha=a, color=C.GOOD)
        q = d.seg(p, 0.12 + i * 0.08, 0.35 + i * 0.08)
        if q > 0:
            x, y = d.lerp(alloc.cx, b.cx, q), d.lerp(alloc.bottom + 30, b.y + 110, q)
            d.chip(c, x, y, blocks[i], C.WARN, size=26)
        if q >= 1:
            local = int(1 + 600 * d.seg(p, 0.55, 1.0)) + i * 1000
            d.label(c, f"next: {local}", b.cx, b.y + 200, C.GOOD, 34, kind="bold")
            d.label(c, "local", b.cx, b.y + 245, C.MUTED, 26)


def s_snowflake(c, p):
    a = d.seg(p, 0, 0.12)
    d.label(c, "64-bit ID", d.MARGIN, 560, C.MUTED, 32, a, "left", "mono")
    bar = Box(d.MARGIN, 590, d.CONTENT_W, 130)
    parts = [(1, C.LINE, "", ""), (41, C.ACCENT, "time (ms)", "41 bits"),
             (10, C.PURPLE, "shard", "10"), (12, C.GOOD, "seq", "12")]
    x = bar.x
    for i, (bits, col, name, size) in enumerate(parts):
        w = bar.w * bits / 64
        s = d.seg(p, 0.08 + i * 0.12, 0.25 + i * 0.12)
        d.rrect(c, Box(x + 2, bar.y, w - 4, bar.h), 14, fill=col, alpha=a * (0.25 + 0.75 * s))
        if name:
            d.label(c, name, x + w / 2, bar.y + 78, C.BG, 32 if w > 160 else 26, s, kind="bold")
            d.label(c, size, x + w / 2, bar.bottom + 46, C.MUTED, 28, s, kind="mono")
        x += w
    s = d.seg(p, 0.6, 0.72)
    d.label(c, "id = time << 22 | shard << 12 | seq", 540, 920, C.TEXT, 36, s, kind="mono")
    s2 = d.seg(p, 0.75, 0.87)
    d.check(c, 300, 1060, 44, C.GOOD, s2)
    d.label(c, "no coordination per write", 340, 1075, C.GOOD, 40, s2, "left", "bold")


def s_tradeoff(c, p):
    a = d.seg(p, 0, 0.12)
    ids = [("1001", "A"), ("2001", "B"), ("1002", "A"), ("3001", "C"), ("2002", "B"), ("1003", "A")]
    for i, (v, srv) in enumerate(ids):
        s = d.seg(p, 0.05 + i * 0.06, 0.15 + i * 0.06)
        y = 500 + i * 82
        d.chip(c, 380, y, v, C.PALETTE[" ABC".index(srv)], s, size=32)
        d.label(c, f"server {srv}", 520, y + 11, C.MUTED, 30, s, "left")
    rows = [(d.check, C.GOOD, "unique"), (d.check, C.GOOD, "roughly time-ordered"), (d.cross, C.BAD, "gap-free")]
    for i, (mark, col, txt) in enumerate(rows):
        s = d.seg(p, 0.5 + i * 0.1, 0.6 + i * 0.1)
        y = 1040 + i * 72
        mark(c, 300, y, 40, col, s)
        d.label(c, txt, 340, y + 14, col, 40, s, "left", "bold")


SEQUENCES = Reel(
    slug="sequence-counter-contention",
    part=5,
    title="Sequence counter contention",
    hook="Your auto-increment ID is a *global lock* in disguise.",
    beats=[
        Beat("Auto-increment: every insert asks *one counter* for the next number.", s_counter),
        Beat("At scale, that counter is a *hot spot*: writers queue up behind it.", s_queue),
        Beat("Fix 1: hand out *ID blocks*. Each server takes 1,000 IDs, then works locally.", s_blocks),
        Beat("Fix 2: build IDs locally from *time* + *shard id* + *sequence* (Snowflake-style).", s_snowflake),
        Beat("Trade-off: IDs are *unique* and *roughly ordered*, but *not gap-free*.", s_tradeoff),
    ],
    takeaway="Coordinate *rarely*. Generate IDs *locally*.",
    description=(
        "A single sequence (AUTO_INCREMENT, SERIAL, a Redis INCR) puts every write in one line. "
        "In a sharded system it becomes the bottleneck — and a single point of failure.\n\n"
        "• Block allocation: each server reserves a range (e.g. 1,000 IDs) and hands them out locally.\n"
        "• Snowflake-style IDs: timestamp + shard/machine id + per-millisecond sequence. No coordination.\n"
        "• Or UUIDv7 if 128 bits are fine.\n\n"
        "The cost: gaps and only rough ordering. Does your app depend on gap-free IDs?"
    ),
    hashtags=COMMON_TAGS + ["#snowflakeid", "#uuid"],
)


# =========================================================== 6. Micro-batching and buffer management
APP, DB = Box(80, 620, 240, 300), Box(760, 620, 240, 300)


def _endpoints(c, a, db_label="database"):
    d.node(c, APP, "app", alpha=a)
    d.node(c, DB, db_label, alpha=a, color=C.PURPLE)


def b_single(c, p):
    a = d.seg(p, 0, 0.12)
    _endpoints(c, a)
    trips = 0
    for k, q in d.flow(p, 14, start=0.08, step=0.055, travel=0.1):
        if q >= 1:
            trips += 1
        elif q > 0:
            d.moving_dot(c, APP.right, APP.cy, DB.x, DB.cy, q, C.WARN, 12)
            if q > 0.85:
                d.chip(c, DB.cx, DB.y - 40, "commit", C.WARN, size=24)
    d.label(c, f"round trips: {trips}", 540, 1060, C.WARN, 44, a, kind="bold")
    d.label(c, "1 write = 1 network trip + 1 commit", 540, 1140, C.MUTED, 34, d.seg(p, 0.4, 0.55))


def _buffer(c, b: Box, filled: int, a: float, cap: int = 10, color: int = C.ACCENT, border: int = C.LINE):
    d.rrect(c, b, 20, fill=C.PANEL, stroke=border, sw=4, alpha=a)
    d.text(c, "buffer", b.x + 20, b.y + 42, d.font("mono", 26), C.MUTED, a)
    for i in range(cap):
        x = b.x + 40 + (i % 5) * ((b.w - 80) / 4)
        y = b.y + 100 + (i // 5) * 80
        d.circle(c, x, y, 24, color if i < filled else C.PANEL_2, a)


def b_batch(c, p):
    a = d.seg(p, 0, 0.12)
    _endpoints(c, a)
    buf = Box(360, 640, 360, 260)
    filled = 0
    for k, q in d.flow(p, 10, start=0.06, step=0.045, travel=0.08):
        if q >= 1:
            filled += 1
        elif q > 0:
            d.moving_dot(c, APP.right, APP.cy, buf.x + 20, buf.cy, q, C.ACCENT, 12)
    send = d.seg(p, 0.6, 0.8)
    _buffer(c, buf, 0 if send > 0 else filled, a)
    if 0 < send < 1:
        d.chip(c, d.lerp(buf.cx, DB.cx, send), buf.cy, "batch × 10", C.GOOD, size=28)
    d.label(c, f"round trips: {1 if send >= 1 else 0}", 540, 1060, C.GOOD, 44, a, kind="bold")
    d.label(c, "10 writes = 1 network trip + 1 commit", 540, 1140, C.MUTED, 34, d.seg(p, 0.75, 0.85))


def _clock(c, cx, cy, r, frac, a, color):
    d.circle(c, cx, cy, r, C.PANEL, a)
    c.drawArc(skia.Rect.MakeXYWH(cx - r, cy - r, 2 * r, 2 * r), -90, 360 * d.clamp(frac), False,
              d.paint(color, a, stroke=14))
    d.label(c, "20 ms", cx, cy + 12, C.TEXT, 32, a, kind="bold")


def b_triggers(c, p):
    a = d.seg(p, 0, 0.12)
    for row_i, (y, size_fill, clock, trigger) in enumerate([
        (560, d.seg(p, 0.05, 0.35), d.seg(p, 0.05, 0.35) * 0.45, "flush: size (500 rows)"),
        (900, 0.4 * d.seg(p, 0.45, 0.85), d.seg(p, 0.45, 0.85), "flush: timer (20 ms)"),
    ]):
        ra = a if row_i == 0 else d.seg(p, 0.42, 0.5)
        bar = Box(d.MARGIN, y, 660, 80)
        d.rrect(c, bar, 18, fill=C.PANEL, stroke=C.LINE, sw=3, alpha=ra)
        if size_fill > 0:
            d.rrect(c, Box(bar.x, bar.y, max(30, bar.w * size_fill), bar.h), 18, fill=C.ACCENT, alpha=ra)
        d.line(c, bar.right - 4, bar.y - 16, bar.right - 4, bar.bottom + 16, C.WARN, 4, ra)
        d.label(c, "500", bar.right - 4, bar.y - 26, C.WARN, 28, ra, kind="mono")
        _clock(c, 880, y + 40, 72, clock, ra, C.WARN)
        fired = size_fill >= 0.999 or clock >= 0.999
        d.chip(c, 400, y + 150, trigger, C.GOOD, ra * fired, size=30)


def b_backpressure(c, p):
    a = d.seg(p, 0, 0.12)
    buf = Box(360, 600, 400, 300)
    _buffer(c, buf, 10, a, color=C.WARN, border=C.BAD)
    d.label(c, "FULL", buf.cx, buf.y + 42 + 0, C.BAD, 30, a, "center", "mono")
    d.line(c, buf.x - 30, buf.y - 20, buf.x - 30, buf.bottom + 20, C.BAD, 8, a)
    for i in range(4):
        y = buf.y + 40 + i * 70
        x = d.lerp(90, buf.x - 70 - i * 6, d.seg(p, 0.1 + i * 0.05, 0.4 + i * 0.05))
        d.circle(c, x, y, 18, C.ACCENT, a)
    d.chip(c, 540, 1010, "slow down producers (backpressure)", C.WARN, d.seg(p, 0.4, 0.52), size=28)
    gauge = Box(840, 600, 120, 300)
    d.rrect(c, gauge, 18, fill=C.PANEL, stroke=C.LINE, sw=3, alpha=a)
    d.rrect(c, Box(gauge.x, gauge.bottom - 150, gauge.w, 150), 18, fill=C.GOOD, alpha=a)
    d.label(c, "memory", gauge.cx, gauge.bottom + 44, C.MUTED, 28, a)
    d.label(c, "bounded", gauge.cx, gauge.bottom + 84, C.GOOD, 30, d.seg(p, 0.55, 0.65), kind="bold")


def b_ack(c, p):
    a = d.seg(p, 0, 0.12)
    callers = [(170, 520 + i * 150) for i in range(5)]
    for i, (x, y) in enumerate(callers):
        d.chip(c, x, y, f"caller {i + 1}", C.ACCENT, a, size=24)
    db = Box(720, 680, 280, 280)
    d.node(c, db, "database", alpha=a, color=C.PURPLE)
    send = d.seg(p, 0.08, 0.35)
    if 0 < send < 1:
        d.chip(c, d.lerp(400, db.cx, send), 820, "batch", C.WARN, size=28)
    commit = d.seg(p, 0.35, 0.45)
    d.chip(c, db.cx, db.y + 150, "COMMIT", C.GOOD, commit, size=30)
    for i, (x, y) in enumerate(callers):
        q = d.seg(p, 0.5 + i * 0.06, 0.62 + i * 0.06)
        d.arrow(c, db.x - 10, db.cy, x + 120, y, C.GOOD, q, 4, 16)
        d.check(c, x + 150, y, 34, C.GOOD, q >= 1)
    d.label(c, "no ack before commit", 540, 1260, C.MUTED, 34, d.seg(p, 0.85, 0.95))


BATCHING = Reel(
    slug="micro-batching-buffer-management",
    part=6,
    title="Micro-batching and buffer management",
    hook="10,000 writes per second. *10,000 round trips?* No.",
    beats=[
        Beat("One write per request: every write pays a *round trip* and a *commit*.", b_single),
        Beat("Micro-batch: collect writes in a *buffer*, then send them *together*.", b_batch),
        Beat("Flush when the buffer is *full* or when a *timer* fires — whichever comes first.", b_triggers),
        Beat("Cap the buffer. When it is full, *push back* on producers. Do not grow memory.", b_backpressure),
        Beat("Acknowledge callers *only after* the batch is durable.", b_ack),
    ],
    takeaway="Batch by *size or time*. *Bound* the buffer. *Ack after* the commit.",
    description=(
        "Per-row writes waste most of their time on network round trips and commits. "
        "Micro-batching trades a few milliseconds of latency for much higher throughput.\n\n"
        "• Flush on max size (e.g. 500 rows) OR max wait (e.g. 20 ms).\n"
        "• Bound the buffer and apply backpressure when it is full — an unbounded buffer is an outage waiting to happen.\n"
        "• Acknowledge only after the batch is committed, or a crash loses acknowledged data.\n\n"
        "What batch size and flush interval do you use?"
    ),
    hashtags=COMMON_TAGS + ["#kafka", "#performance"],
)


# =========================================================== 7. Cross-shard user-to-conversation mapping
CHATS = [("chat A", C.CYAN), ("chat B", C.PURPLE), ("chat C", C.WARN)]


def x_by_conversation(c, p):
    a = d.seg(p, 0, 0.12)
    nodes = d.row(3, 600, 560)
    for i, b in enumerate(nodes):
        d.node(c, b, f"shard {i}", alpha=a, sub="by conversation_id")
        d.chip(c, b.cx, b.y + 140, CHATS[i][0], CHATS[i][1], a, size=28)
    count = [0, 0, 0]
    for k, q in d.flow(p, 12, start=0.12, step=0.05, travel=0.12):
        i = k % 3
        b = nodes[i]
        if q >= 1:
            count[i] += 1
        elif q > 0:
            d.moving_dot(c, 540, 500, b.cx, b.y + 210 + count[i] * 46, q, CHATS[i][1], 12)
    for i, b in enumerate(nodes):
        for j in range(count[i]):
            d.rrect(c, Box(b.x + 30, b.y + 196 + j * 46, b.w - 60, 30), 10, fill=CHATS[i][1], alpha=0.85)


def x_problem(c, p):
    a = d.seg(p, 0, 0.12)
    ana = d.chip(c, 540, 500, "Ana: list my chats", C.PINK, a, size=32)
    nodes = d.row(3, 720, 340)
    for i, b in enumerate(nodes):
        d.node(c, b, f"shard {i}", alpha=a)
        d.chip(c, b.cx, b.y + 150, CHATS[i][0], CHATS[i][1], a, size=28)
        d.arrow(c, 540, ana.bottom + 8, b.cx, b.y - 10, C.BAD, d.seg(p, 0.2 + i * 0.08, 0.45 + i * 0.08),
                4, 16, dashed=True)
    d.label(c, "?", 540, 680, C.BAD, 60, d.seg(p, 0.5, 0.6), kind="black")
    d.chip(c, 540, 1170, "scan every shard?", C.BAD, d.seg(p, 0.6, 0.72), size=32, outline=True)


def x_inbox(c, p):
    a = d.seg(p, 0, 0.12)
    outer = Box(80, 480, 920, 640)
    d.node(c, outer, "user shard 1", alpha=a, color=C.PINK, sub="inbox · sharded by user_id")
    d.table(c, Box(120, 620, 840, 420), ["user", "chat", "last message"],
            [["Ana", "chat A", "2 min ago"], ["Ana", "chat B", "1 h ago"], ["Ana", "chat C", "yesterday"]],
            alpha=a, size=32, highlight={0, 1, 2}, hl_color=C.PINK, shown=max(0.01, d.seg(p, 0.15, 0.6)))
    d.label(c, "user → conversation ids", 540, 1200, C.PINK, 38, d.seg(p, 0.6, 0.72), kind="bold")


def x_read(c, p):
    a = d.seg(p, 0, 0.12)
    ana = d.chip(c, 280, 480, "Ana", C.PINK, a, size=32)
    inbox = Box(80, 600, 400, 260)
    d.node(c, inbox, "inbox", alpha=a, color=C.PINK, sub="Ana's shard")
    d.chip(c, inbox.cx, inbox.y + 170, "A, B, C", C.PINK, a, size=28, outline=True)
    d.arrow(c, ana.cx, ana.bottom + 8, inbox.cx, inbox.y - 8, C.GOOD, d.seg(p, 0.1, 0.3), 5, 18)
    d.label(c, "1", ana.cx + 40, 560, C.GOOD, 34, d.seg(p, 0.1, 0.3), kind="black")
    chats = CHATS + [("chat D", C.MUTED)]
    for i, (name, col) in enumerate(chats):
        b = Box(580, 460 + i * 185, 420, 150)
        used = i < 3
        d.node(c, b, f"shard {i + 2}", alpha=a * (1 if used else 0.3), color=col if used else C.LINE, label_size=26)
        d.chip(c, b.cx, b.y + 100, name, col, a * (1 if used else 0.3), size=26)
        if used:
            d.arrow(c, inbox.right + 8, inbox.cy, b.x - 10, b.cy, C.GOOD, d.seg(p, 0.4 + i * 0.08, 0.6 + i * 0.08), 4, 16)
    d.label(c, "2", 530, 700, C.GOOD, 34, d.seg(p, 0.4, 0.55), kind="black")
    d.label(c, "only the shards you need", 540, 1250, C.GOOD, 38, d.seg(p, 0.75, 0.85), kind="bold")


def x_write(c, p):
    a = d.seg(p, 0, 0.12)
    d.chip(c, 540, 480, "new message in chat A", C.CYAN, a, size=30)
    chat = Box(330, 560, 420, 150)
    d.node(c, chat, "chat A shard", alpha=a, color=C.CYAN)
    d.arrow(c, 540, 515, 540, chat.y - 8, C.CYAN, d.seg(p, 0.05, 0.2), 4, 16)
    q = Box(200, 790, 680, 110)
    d.rrect(c, q, 20, fill=C.PANEL, stroke=C.WARN, sw=4, alpha=a)
    d.text(c, "queue (e.g. Kafka)", q.x + 20, q.y + 40, d.font("mono", 26), C.WARN, a)
    filled = int(8 * d.seg(p, 0.2, 0.4))
    for i in range(8):
        d.rrect(c, Box(q.x + 20 + i * 80, q.y + 58, 64, 36), 8, fill=C.WARN if i < filled else C.PANEL_2, alpha=a)
    d.arrow(c, 540, chat.bottom + 8, 540, q.y - 8, C.WARN, d.seg(p, 0.15, 0.3), 4, 16)
    users = d.row(3, 1020, 190)
    for i, (b, name) in enumerate(zip(users, ["Ana", "Ben", "Chen"])):
        s = d.seg(p, 0.45 + i * 0.1, 0.65 + i * 0.1)
        d.node(c, b, f"{name}'s shard", alpha=a, color=C.PINK, label_size=26)
        d.arrow(c, 540, q.bottom + 8, b.cx, b.y - 8, C.PINK, s, 4, 16)
        d.check(c, b.cx - 50, b.y + 120, 36, C.GOOD, s >= 1)
        d.label(c, "inbox", b.cx + 20, b.y + 132, C.TEXT, 30, s >= 1, kind="bold")


CONVERSATIONS = Reel(
    slug="cross-shard-user-conversation-mapping",
    part=7,
    title="Cross-shard user-to-conversation mapping",
    hook="A chat has 3 members on *3 different shards*. Where does it live?",
    beats=[
        Beat("Shard messages by *conversation_id*: one chat's messages stay together.", x_by_conversation),
        Beat("But 'list my chats' is *per user* — and Ana's chats are on 3 shards.", x_problem),
        Beat("Add an *inbox* table, sharded by *user_id*: user → conversation ids.", x_inbox),
        Beat("Read: *1 query* on Ana's shard, then only the chat shards she needs.", x_read),
        Beat("Write: a new message updates *each member's inbox* — async, through a queue.", x_write),
    ],
    takeaway="Shard each entity by *its own key*. Connect them with a *mapping table*.",
    description=(
        "Many-to-many data (users ↔ conversations, users ↔ groups) never fits one shard key.\n\n"
        "• Shard conversations/messages by conversation_id, so a chat's history is on one shard.\n"
        "• Keep a per-user inbox/mapping table sharded by user_id.\n"
        "• Reads: inbox first, then fetch only the shards you need.\n"
        "• Writes: fan out inbox updates through a queue, with idempotent consumers.\n\n"
        "How would you handle a group chat with 100,000 members?"
    ),
    hashtags=COMMON_TAGS + ["#chatapp", "#messaging"],
)


# =========================================================== 8. Denormalization and write amplification
USER = Box(80, 560, 400, 260)
POSTS = [Box(580, 470 + i * 250, 420, 210) for i in range(3)]


def _layout(c, a, avatar="avatar v1", copies: list[float] | None = None, copy_label="Ana · v1",
            joins: float = 0.0):
    d.node(c, USER, "users shard", alpha=a, color=C.CYAN)
    d.chip(c, USER.cx, USER.y + 150, f"Ana · {avatar}", C.CYAN, a, size=26)
    for i, b in enumerate(POSTS):
        d.node(c, b, f"posts shard {i}", alpha=a, label_size=26)
        d.label(c, "post by Ana", b.cx, b.y + 100, C.TEXT, 30, a, kind="semi")
        if copies and copies[i] >= 1:
            d.chip(c, b.cx, b.y + 155, copy_label, C.GOOD, a, size=24)
        if joins > 0:
            d.arrow(c, b.x - 10, b.cy, USER.right + 10, USER.cy, C.BAD, joins, 4, 16, dashed=True)


def n_normalized(c, p):
    a = d.seg(p, 0, 0.12)
    _layout(c, a, joins=d.seg(p, 0.2, 0.5))
    d.label(c, "every feed read → extra hops", 540, 1255, C.BAD, 38, d.seg(p, 0.5, 0.65), kind="bold")


def n_denormalized(c, p):
    a = d.seg(p, 0, 0.12)
    copies = [d.seg(p, 0.15 + i * 0.1, 0.4 + i * 0.1) for i in range(3)]
    _layout(c, a, copies=copies)
    for i, q in enumerate(copies):
        if 0 < q < 1:
            b = POSTS[i]
            d.chip(c, d.lerp(USER.cx, b.cx, q), d.lerp(USER.y + 150, b.y + 155, q), "Ana · v1", C.GOOD, size=24)
    d.label(c, "reads stay on one shard", 540, 1255, C.GOOD, 38, d.seg(p, 0.7, 0.8), kind="bold")


def n_amplification(c, p):
    a = d.seg(p, 0, 0.12)
    changed = p > 0.15
    ups = [d.seg(p, 0.25 + i * 0.12, 0.45 + i * 0.12) for i in range(3)]
    _layout(c, a, avatar="avatar v2" if changed else "avatar v1", copies=[1, 1, 1], copy_label="Ana · v1")
    for i, q in enumerate(ups):
        b = POSTS[i]
        d.arrow(c, USER.right + 10, USER.cy, b.x - 10, b.cy, C.WARN, q, 4, 16)
        if q >= 1:
            d.chip(c, b.cx, b.y + 155, "Ana · v2", C.WARN, size=24)
    writes = 1 + sum(q >= 1 for q in ups) if changed else 0
    d.label(c, f"1 update → {writes} writes", 280, 920, C.WARN, 40, a * changed, kind="bold")
    d.label(c, "1,000 posts → 1,001 writes", 280, 990, C.BAD, 34, d.seg(p, 0.8, 0.9), kind="bold")


def n_safely(c, p):
    a = d.seg(p, 0, 0.12)
    src = Box(80, 560, 280, 220)
    d.node(c, src, "source of truth", alpha=a, color=C.CYAN, label_size=26)
    d.chip(c, src.cx, src.y + 150, "avatar v2", C.CYAN, a, size=26)
    log = Box(400, 600, 260, 140)
    d.rrect(c, log, 18, fill=C.PANEL, stroke=C.WARN, sw=4, alpha=a)
    d.text(c, "event log", log.x + 20, log.y + 40, d.font("mono", 26), C.WARN, a)
    for i in range(5):
        d.rrect(c, Box(log.x + 20 + i * 46, log.y + 66, 36, 44), 8, fill=C.WARN, alpha=a * (i < 1 + 4 * d.seg(p, 0.1, 0.4)))
    d.arrow(c, src.right + 6, src.cy, log.x - 6, log.cy, C.WARN, d.seg(p, 0.05, 0.2), 4, 16)
    for i in range(3):
        b = Box(720, 470 + i * 200, 280, 170)
        q = d.seg(p, 0.35 + i * 0.08, 0.55 + i * 0.08)
        d.node(c, b, "copy", alpha=a, color=C.GOOD if q >= 1 else C.LINE, label_size=26)
        d.chip(c, b.cx, b.y + 110, "v2" if q >= 1 else "v1", C.GOOD if q >= 1 else C.MUTED, a, size=26)
        d.arrow(c, log.right + 6, log.cy, b.x - 8, b.cy, C.GOOD, q, 4, 16)
    d.chip(c, 540, 1130, "async", C.ACCENT, d.seg(p, 0.6, 0.7), size=30)
    d.chip(c, 540, 1215, "apply only if version is newer", C.GOOD, d.seg(p, 0.72, 0.82), size=28)


def n_when(c, p):
    a = d.seg(p, 0, 0.12)
    q = Box(140, 470, 840, 720)
    half_w, half_h = q.w / 2, q.h / 2
    tl = Box(q.x, q.y, half_w, half_h)
    br = Box(q.x + half_w, q.y + half_h, half_w, half_h)
    d.rrect(c, q, 24, fill=C.PANEL, stroke=C.LINE, sw=3, alpha=a)
    d.rrect(c, tl, 24, fill=d.mix(C.PANEL, C.GOOD, 0.25), alpha=a)
    d.rrect(c, br, 24, fill=d.mix(C.PANEL, C.BAD, 0.22), alpha=a)
    d.line(c, q.cx, q.y, q.cx, q.bottom, C.LINE, 3, a)
    d.line(c, q.x, q.cy, q.right, q.cy, C.LINE, 3, a)
    d.label(c, "read often · changes rarely", tl.cx, tl.y + 50, C.GOOD, 26, a, kind="bold")
    d.label(c, "changes often", br.cx, br.y + 50, C.BAD, 26, a, kind="bold")
    d.label(c, "↑ reads", q.x, q.y - 16, C.MUTED, 26, a, "left")
    d.label(c, "changes →", q.right, q.bottom + 40, C.MUTED, 24, a, "right")
    items = [("username", tl.cx, tl.y + 115, C.GOOD), ("avatar", tl.cx, tl.y + 185, C.GOOD),
             ("product title", tl.cx, tl.y + 255, C.GOOD),
             ("stock count", br.cx, br.y + 115, C.BAD), ("last_seen_at", br.cx, br.y + 185, C.BAD)]
    for i, (name, x, y, col) in enumerate(items):
        s = d.seg(p, 0.15 + i * 0.08, 0.3 + i * 0.08)
        d.chip(c, x, y + (1 - s) * 30, name, col, s, size=26)
    d.check(c, tl.cx - 100, tl.bottom - 50, 36, C.GOOD, d.seg(p, 0.6, 0.7))
    d.label(c, "copy it", tl.cx - 60, tl.bottom - 38, C.GOOD, 32, d.seg(p, 0.6, 0.7), "left", "bold")
    d.cross(c, br.cx - 170, br.bottom - 50, 36, C.BAD, d.seg(p, 0.7, 0.8))
    d.label(c, "keep in one place", br.cx - 130, br.bottom - 38, C.BAD, 28, d.seg(p, 0.7, 0.8), "left", "bold")


DENORMALIZATION = Reel(
    slug="denormalization-write-amplification",
    part=8,
    title="Denormalization and write amplification",
    hook="Copying data makes reads fast. It also makes *every write cost more*.",
    beats=[
        Beat("Normalized: store each fact *once*, join at read time. Across shards, joins are *expensive*.", n_normalized),
        Beat("Denormalized: copy the fields a read needs *next to* that read.", n_denormalized),
        Beat("*Write amplification*: Ana changes her avatar, and 1 update becomes N writes.", n_amplification),
        Beat("Do it safely: one *source of truth*, copies updated *async*, updates *idempotent*.", n_safely),
        Beat("Copies are *briefly stale*. Copy data that is *read often* and *changes rarely*.", n_when),
    ],
    takeaway="Denormalize *read-heavy, write-light* data — and *measure* the write amplification.",
    description=(
        "In a sharded database, joins across shards are slow, so we copy data next to the reads that need it. "
        "Every copy is a future write.\n\n"
        "• 1 logical update → 1 + N physical writes (N = number of copies).\n"
        "• Keep one source of truth and update copies asynchronously from an event log.\n"
        "• Make updates idempotent and versioned, so retries and reordering are safe.\n"
        "• Good candidates: read often, change rarely (names, avatars, titles).\n\n"
        "That's the full Sharding 101 series. Which part should get a deep dive?"
    ),
    hashtags=COMMON_TAGS + ["#datamodeling", "#eventdriven"],
)

REELS = [SEQUENCES, BATCHING, CONVERSATIONS, DENORMALIZATION]
