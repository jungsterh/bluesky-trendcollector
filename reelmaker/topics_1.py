"""Parts 1-4: shard keys, colocation, logical/physical mapping, hot shards."""

from __future__ import annotations

from . import draw as d
from .draw import Box, C
from .model import Beat, Reel

COMMON_TAGS = ["#systemdesign", "#databases", "#sharding", "#distributedsystems",
               "#softwareengineering", "#backend", "#scalability"]


def stack(c, b: Box, n: int, color: int, alpha: float = 1.0, top: float = 80, max_items: int = 5) -> None:
    for i in range(min(n, max_items)):
        d.rrect(c, Box(b.x + 22, b.y + top + i * 34, b.w - 44, 26), 8, fill=color, alpha=alpha * 0.9)


# =========================================================== 1. Shard key selection
def _keys_into_nodes(c, p, nodes, targets, labels, src, colors, base_counts=None, load_div=4.0,
                     hot_from=None, node_labels=None, subs=None, a=1.0):
    counts = list(base_counts or [0] * len(nodes))
    moving = []
    for k, q in d.flow(p, len(targets)):
        if q >= 1:
            counts[targets[k]] += 1
        elif q > 0:
            moving.append((k, q))
    for i, b in enumerate(nodes):
        hot = d.clamp((counts[i] - hot_from) / 4) if hot_from is not None else 0
        d.node(c, b, node_labels[i] if node_labels else f"shard {i}", load=min(1, counts[i] / load_div),
               alpha=a, hot=hot, sub=subs[i] if subs else None)
        stack(c, b, counts[i], colors[i], a, top=110 if subs else 80)
    for k, q in moving:
        b = nodes[targets[k]]
        e = d.ease(q)
        d.chip(c, d.lerp(src[0], b.cx, e), d.lerp(src[1], b.y + 110, e), labels[k], colors[targets[k]], size=24)
    return counts


def k_intro(c, p):
    a = d.seg(p, 0, 0.12)
    d.chip(c, 540, 510, "shard = hash(user_id) % 4", C.ACCENT, a, size=34)
    nodes = d.row(4, 860, 320)
    targets = [2, 0, 3, 1, 1, 3, 0, 2, 3, 0, 2, 1]
    labels = ["u:17", "u:42", "u:8", "u:93", "u:5", "u:61", "u:30", "u:77", "u:12", "u:56", "u:3", "u:88"]
    _keys_into_nodes(c, p, nodes, targets, labels, (540, 600), C.PALETTE[:4], a=a)


def k_time(c, p):
    a = d.seg(p, 0, 0.12)
    d.chip(c, 540, 510, "shard by created_at", C.BAD, a, size=34, outline=True)
    nodes = d.row(4, 860, 320)
    targets = [3] * 10
    labels = [f"12:0{i}" for i in range(10)]
    counts = _keys_into_nodes(c, p, nodes, targets, labels, (540, 600), [C.MUTED, C.MUTED, C.MUTED, C.BAD],
                              base_counts=[3, 3, 3, 0], load_div=6, hot_from=3,
                              node_labels=["Jan", "Feb", "Mar", "Apr"], subs=["", "", "", "← now"], a=a)
    if counts[3] >= 5:
        d.label(c, "100% of new writes → one shard", 540, 1238, C.BAD, 38, d.seg(p, 0.55, 0.7), kind="bold")


def k_country(c, p):
    a = d.seg(p, 0, 0.12)
    d.chip(c, 540, 510, "shard by country", C.BAD, a, size=34, outline=True)
    g = d.seg(p, 0.1, 0.6)
    boxes = d.row(4, 600, 520)
    d.bars(c, boxes, [0.95 * g, 0.42 * g, 0.3 * g, 0.05 * g], alpha=a,
           labels=["US", "IN, BR", "DE, FR, UK", "NZ, IS"])
    d.label(c, "a few values, very uneven", 540, 1238, C.BAD, 38, d.seg(p, 0.6, 0.75), kind="bold")


def k_good(c, p):
    a = d.seg(p, 0, 0.12)
    d.chip(c, 540, 510, "shard by hash(user_id)", C.GOOD, a, size=34)
    g = d.seg(p, 0.1, 0.6)
    boxes = d.row(4, 600, 520)
    d.bars(c, boxes, [0.52 * g, 0.49 * g, 0.55 * g, 0.5 * g], alpha=a, colors=[C.GOOD] * 4,
           labels=["shard 0", "shard 1", "shard 2", "shard 3"])
    s = d.seg(p, 0.6, 0.75)
    d.check(c, 360, 1225, 44, C.GOOD, s)
    d.label(c, "even spread", 400, 1240, C.GOOD, 38, s, "left", kind="bold")


def k_scatter(c, p):
    a1 = d.seg(p, 0, 0.1)
    q1 = d.chip(c, 540, 500, "WHERE email = ?", C.BAD, a1, size=32, outline=True)
    top = d.row(4, 640, 150)
    for i, b in enumerate(top):
        d.node(c, b, f"shard {i}", alpha=a1, label_size=26)
        d.arrow(c, 540, q1.bottom + 6, b.cx, b.y - 8, C.BAD, d.seg(p, 0.08 + i * 0.04, 0.3 + i * 0.04), 5, 18)
    d.label(c, "asks all 4 shards", 540, 845, C.BAD, 36, d.seg(p, 0.3, 0.4), kind="bold")

    a2 = d.seg(p, 0.45, 0.55)
    q2 = d.chip(c, 540, 930, "WHERE user_id = 42", C.GOOD, a2, size=32, outline=True)
    bottom = d.row(4, 1050, 150)
    for i, b in enumerate(bottom):
        d.node(c, b, f"shard {i}", alpha=a2 * (1 if i == 2 else 0.35), label_size=26,
               color=C.GOOD if i == 2 else C.ACCENT)
    d.arrow(c, 540, q2.bottom + 6, bottom[2].cx, bottom[2].y - 8, C.GOOD, d.seg(p, 0.55, 0.7), 5, 18)
    d.label(c, "asks 1 shard", 540, 1250, C.GOOD, 36, d.seg(p, 0.7, 0.8), kind="bold")


SHARD_KEY = Reel(
    slug="shard-key-selection",
    part=1,
    title="Shard key selection",
    hook="Pick the wrong *shard key* and no amount of hardware will save you.",
    beats=[
        Beat("A *shard key* decides which shard owns each row.", k_intro),
        Beat("Bad key: *created_at*. Every new row lands on the newest shard.", k_time),
        Beat("Bad key: *country*. Few values, and a very uneven spread.", k_country),
        Beat("Good key: *user_id*. Many values, even spread, and it is in most queries.", k_good),
        Beat("Queries *without* the shard key must ask *every* shard.", k_scatter),
    ],
    takeaway="Choose a key with *high cardinality* and *even spread* that your *hottest queries* already filter by.",
    description=(
        "Your shard key decides where every row lives — and how every query runs.\n\n"
        "• Time-based keys (created_at) send all new writes to one shard.\n"
        "• Low-cardinality keys (country, status) give you a few huge shards.\n"
        "• A good key has many distinct values, spreads load evenly, and appears in your most "
        "frequent queries, so they hit one shard instead of all of them.\n\n"
        "What shard key did you pick last time, and would you pick it again?"
    ),
    hashtags=COMMON_TAGS + ["#shardkey", "#postgresql"],
)


# =========================================================== 2. Data colocation
def c_split(c, p):
    a = d.seg(p, 0, 0.12)
    d.chip(c, 540, 500, "users JOIN orders", C.ACCENT, a, size=34, outline=True)
    left, right = Box(80, 620, 380, 400), Box(620, 620, 380, 400)
    d.node(c, left, "shard A", alpha=a, sub="users")
    d.node(c, right, "shard B", alpha=a, sub="orders")
    for i, s in enumerate(["user 7", "user 9", "user 12"]):
        d.chip(c, left.cx, left.y + 170 + i * 70, s, C.CYAN, a, size=26)
    for i, s in enumerate(["order 31 · u7", "order 32 · u9", "order 35 · u7"]):
        d.chip(c, right.cx, right.y + 170 + i * 70, s, C.WARN, a, size=26)
    d.line(c, left.right + 10, 820, right.x - 10, 820, C.BAD, 4, a, dashed=True)
    trips = 0
    for k in range(5):
        q = (p - 0.15 - k * 0.15) / 0.15
        if q >= 1:
            trips += 1
        elif q > 0:
            x1, x2 = (left.right, right.x) if k % 2 == 0 else (right.x, left.right)
            d.circle(c, d.lerp(x1, x2, d.ease(q)), 820, 14, C.BAD)
    d.label(c, "network", 540, 880, C.BAD, 30, a)
    d.label(c, f"network round trips: {trips}", 540, 1120, C.BAD, 40, d.seg(p, 0.15, 0.25), kind="bold")


def c_colocate(c, p):
    a = d.seg(p, 0, 0.12)
    d.chip(c, 540, 490, "both tables: shard by user_id", C.GOOD, a, size=32)
    nodes = d.row(3, 760, 470)
    users = [("user 7", C.CYAN), ("user 9", C.PURPLE), ("user 12", C.PINK)]
    for i, b in enumerate(nodes):
        d.node(c, b, f"shard {i}", alpha=a)
        d.chip(c, b.cx, b.y + 110, users[i][0], users[i][1], a, size=26)
    orders = [(0, "o31"), (1, "o32"), (0, "o35"), (2, "o36"), (1, "o40"), (2, "o41")]
    slots = [0, 0, 0]
    pool_x = [180 + i * 144 for i in range(6)]
    for k, q in d.flow(p, len(orders), start=0.2, step=0.07, travel=0.18):
        u, name = orders[k]
        col = users[u][1]
        if q <= 0:
            d.chip(c, pool_x[k], 600, name, col, a, size=26, outline=True)
        elif q < 1:
            e = d.ease(q)
            tx, ty = nodes[u].cx, nodes[u].y + 190 + slots[u] * 64
            d.chip(c, d.lerp(pool_x[k], tx, e), d.lerp(600, ty, e), name, col, size=26, outline=True)
        else:
            d.chip(c, nodes[u].cx, nodes[u].y + 190 + slots[u] * 64, name, col, size=26, outline=True)
            slots[u] += 1


def c_local(c, p):
    a = d.seg(p, 0, 0.12)
    outer = Box(80, 480, 920, 740)
    d.node(c, outer, "shard 0", alpha=a, color=C.GOOD)
    d.table(c, Box(120, 560, 330, 230), ["id", "name"], [["7", "Ana"]], alpha=a, size=28,
            highlight={0}, hl_color=C.CYAN)
    d.text(c, "users", 135, 830, d.font("mono", 26), C.MUTED, a)
    d.table(c, Box(500, 560, 460, 330), ["id", "user", "total"],
            [["31", "7", "$40"], ["35", "7", "$12"], ["58", "7", "$9"]], alpha=a, size=28,
            highlight={0, 1, 2}, hl_color=C.CYAN, shown=d.seg(p, 0.1, 0.4) or 0.01)
    d.text(c, "orders", 515, 930, d.font("mono", 26), C.MUTED, a)
    d.arrow(c, 450, 690, 495, 690, C.GOOD, d.seg(p, 0.35, 0.5), 6, 20)
    s1, s2 = d.seg(p, 0.5, 0.62), d.seg(p, 0.65, 0.77)
    d.check(c, 150, 1010, 40, C.GOOD, s1)
    d.label(c, "JOIN runs on one machine", 190, 1024, C.TEXT, 38, s1, "left", "bold")
    d.check(c, 150, 1110, 40, C.GOOD, s2)
    d.label(c, "transaction on one shard", 190, 1124, C.TEXT, 38, s2, "left", "bold")


def c_reference(c, p):
    a = d.seg(p, 0, 0.12)
    ref = Box(330, 470, 420, 190)
    d.table(c, ref, ["plan", "price"], [["free", "$0"], ["pro", "$12"]], alpha=a, size=28)
    nodes = d.row(4, 860, 300)
    for i, b in enumerate(nodes):
        d.node(c, b, f"shard {i}", alpha=a)
    for k, q in d.flow(p, 4, start=0.2, step=0.1, travel=0.2):
        b = nodes[k]
        if q >= 1:
            d.chip(c, b.cx, b.y + 140, "plans", C.PURPLE, size=26)
        elif q > 0:
            e = d.ease(q)
            d.chip(c, d.lerp(540, b.cx, e), d.lerp(ref.bottom + 10, b.y + 140, e), "plans", C.PURPLE, size=26)
    d.label(c, "small · read-mostly · copied everywhere", 540, 1230, C.PURPLE, 34, d.seg(p, 0.65, 0.8), kind="bold")


COLOCATION = Reel(
    slug="data-colocation",
    part=2,
    title="Data colocation",
    hook="Why is this join so slow? The rows live on *different machines*.",
    beats=[
        Beat("*users* on one shard, *orders* on another: every join crosses the network.", c_split),
        Beat("Fix: shard *both* tables by the same key — *user_id*.", c_colocate),
        Beat("Now a user and their orders share a shard: *local joins* and *one-shard transactions*.", c_local),
        Beat("Small, read-mostly tables (*plans*, *countries*): copy them to *every* shard.", c_reference),
    ],
    takeaway="Data that is *read together* should be *stored together*.",
    description=(
        "Sharding breaks joins — unless related rows live on the same shard.\n\n"
        "• Shard parent and child tables (users, orders, payments) by the same key.\n"
        "• Then joins and transactions for one user stay on one machine.\n"
        "• Replicate small reference tables (plans, countries, currencies) to every shard.\n\n"
        "Which of your tables would NOT fit this pattern?"
    ),
    hashtags=COMMON_TAGS + ["#datamodeling", "#sql"],
)


# =========================================================== 3. Logical vs physical mapping
def m_modulo(c, p):
    a = d.seg(p, 0, 0.12)
    switched = p >= 0.45
    chip_label = "server = key % 5" if switched else "server = key % 4"
    d.chip(c, 540, 500, chip_label, C.WARN if switched else C.ACCENT, a, size=34)
    moved = 0
    for k in range(20):
        col, rw = k % 5, k // 5
        x, y = 160 + col * 190, 640 + rw * 140
        before, after = k % 4, k % 5
        changed = before != after
        reveal = d.seg(p, 0.45 + k * 0.012, 0.5 + k * 0.012)
        color = d.mix(C.PALETTE[before], C.PALETTE[after], reveal)
        if changed and reveal > 0.5:
            moved += 1
            d.circle(c, x, y, 56, C.BAD, 0.9 * reveal)
        d.circle(c, x, y, 48, color, a)
        d.label(c, f"k{k}", x, y + 11, C.BG, 30, a, kind="bold")
    if p > 0.5:
        d.label(c, f"moved: {moved} of 20 keys", 540, 1230, C.BAD, 42, d.seg(p, 0.5, 0.6), kind="bold")


def m_logical(c, p):
    a = d.seg(p, 0, 0.12)
    d.chip(c, 540, 500, "partition = hash(key) % 256", C.ACCENT, a, size=32)
    cells = [Box(140 + (i % 4) * 205, 600 + (i // 4) * 140, 185, 120) for i in range(16)]
    targets = [5, 12, 0, 9, 14, 3, 7, 10, 1, 15, 6, 11]
    hits = [0] * 16
    moving = []
    for k, q in d.flow(p, len(targets), start=0.15, step=0.05, travel=0.15):
        if q >= 1:
            hits[targets[k]] += 1
        elif q > 0:
            moving.append((k, q))
    for i, b in enumerate(cells):
        lit = min(1, hits[i])
        d.rrect(c, b, 16, fill=d.mix(C.PANEL, C.ACCENT, 0.35 * lit), stroke=C.LINE, sw=3, alpha=a)
        d.label(c, f"p{i}", b.cx, b.cy + 12, C.TEXT if lit else C.MUTED, 32, a, kind="bold")
    for k, q in moving:
        b = cells[targets[k]]
        d.circle(c, d.lerp(540, b.cx, d.ease(q)), d.lerp(540, b.cy, d.ease(q)), 14, C.WARN)
    d.label(c, "(16 shown · the number never changes)", 540, 1215, C.MUTED, 32, d.seg(p, 0.5, 0.65))


def m_map(c, p):
    a = d.seg(p, 0, 0.12)
    tb = Box(80, 480, 400, 400)
    d.table(c, tb, ["range", "node"], [["p0–p3", "A"], ["p4–p7", "B"], ["p8–p11", "C"], ["p12–p15", "D"]],
            alpha=a, size=30, shown=max(0.01, d.seg(p, 0.05, 0.4)))
    d.text(c, "partition map", 95, 925, d.font("mono", 28), C.MUTED, a)
    for i in range(4):
        nb = Box(560, 470 + i * 190, 440, 165)
        s = d.seg(p, 0.3 + i * 0.08, 0.45 + i * 0.08)
        d.rrect(c, nb, 20, fill=C.PANEL, stroke=C.PALETTE[i], sw=4, alpha=a)
        d.text(c, f"node {'ABCD'[i]}", nb.x + 24, nb.y + 46, d.font("mono", 28), C.TEXT, a)
        for j in range(4):
            sq = Box(nb.x + 24 + j * 102, nb.y + 70, 88, 70)
            d.rrect(c, sq, 12, fill=C.PALETTE[i], alpha=a * s * 0.85)
            d.label(c, f"p{i * 4 + j}", sq.cx, sq.cy + 10, C.BG, 26, a * s, kind="bold")
        d.arrow(c, tb.right + 6, tb.y + 100 + i * 75, nb.x - 8, nb.cy, C.PALETTE[i], s, 4, 16)


def m_rebalance(c, p):
    a = d.seg(p, 0, 0.12)
    d.chip(c, 540, 490, "map: p3, p7, p11 → E", C.GOOD, d.seg(p, 0.25, 0.35), size=30)
    nodes = d.row(5, 580, 560, gap=18)
    e_in = d.seg(p, 0.08, 0.22)
    slots = lambda b, j: Box(b.x + 14, b.y + 80 + j * 110, b.w - 28, 90)  # noqa: E731
    moves = {3: 0, 7: 1, 11: 2}
    for i, b in enumerate(nodes):
        is_new = i == 4
        d.rrect(c, b, 20, fill=C.PANEL, stroke=C.GOOD if is_new else C.PALETTE[i], sw=4,
                alpha=a * (e_in if is_new else 1))
        d.label(c, f"node {'ABCDE'[i]}", b.cx, b.y + 50, C.TEXT, 28, a * (e_in if is_new else 1), kind="bold")
    moved = 0
    for i in range(4):
        for j in range(4):
            pid = i * 4 + j
            src = slots(nodes[i], j)
            if pid in moves:
                k = moves[pid]
                q = d.seg(p, 0.3 + k * 0.1, 0.55 + k * 0.1)
                dst = slots(nodes[4], k)
                moved += q >= 1
                b = Box(d.lerp(src.x, dst.x, q), d.lerp(src.y, dst.y, q), src.w, src.h)
            else:
                b = src
            d.rrect(c, b, 12, fill=C.PALETTE[i], alpha=a * 0.85)
            d.label(c, f"p{pid}", b.cx, b.cy + 10, C.BG, 26, a, kind="bold")
    d.label(c, f"moved {moved} of 16 partitions (~19%)", 540, 1235, C.GOOD, 40, d.seg(p, 0.75, 0.85), kind="bold")


MAPPING = Reel(
    slug="logical-physical-partition-mapping",
    part=3,
    title="Logical and physical partition mapping",
    hook="Going from 4 to 5 servers moved *80%* of my data. Here is the fix.",
    beats=[
        Beat("hash(key) % N servers: change N and *most keys move*.", m_modulo),
        Beat("Fix: hash keys into many *logical partitions*. That count never changes.", m_logical),
        Beat("A small *map* assigns partitions to physical nodes.", m_map),
        Beat("Add a node: move a few *whole partitions*, then update the map.", m_rebalance),
    ],
    takeaway="Keys → *logical partitions* (fixed). Partitions → *nodes* (a map you can change).",
    description=(
        "Never map keys straight to servers with hash(key) % N — when N changes, almost every key moves.\n\n"
        "Instead, use two layers:\n"
        "1. key → logical partition (hash % 256 or 1024, fixed forever)\n"
        "2. partition → physical node (a small map you can edit)\n\n"
        "Scaling out = moving whole partitions and updating the map. "
        "This is how many real systems (Vitess, Cassandra vnodes, DynamoDB) avoid painful reshards.\n\n"
        "How many logical partitions would you start with?"
    ),
    hashtags=COMMON_TAGS + ["#consistenthashing", "#resharding"],
)


# =========================================================== 4. Hot shards and dedicated shards
def h_whale(c, p):
    a = d.seg(p, 0, 0.12)
    g = d.seg(p, 0.1, 0.55)
    boxes = d.row(16, 640, 560, gap=10)
    vals = [0.06, 0.09, 0.05, 0.08, 0.07, 0.1, 1.0, 0.06, 0.08, 0.05, 0.09, 0.07, 0.06, 0.1, 0.05, 0.08]
    vals = [v * g if i != 6 else 0.08 + 0.92 * d.seg(p, 0.35, 0.7) for i, v in enumerate(vals)]
    d.bars(c, boxes, vals, alpha=a, colors=[C.BAD if i == 6 else C.ACCENT for i in range(16)])
    d.chip(c, boxes[6].cx + 110, 560, "@celebrity", C.BAD, d.seg(p, 0.6, 0.72), size=28)
    d.label(c, "requests per key", 540, 1250, C.MUTED, 32, a)


def h_neighbors(c, p):
    a = d.seg(p, 0, 0.12)
    heat = d.seg(p, 0.15, 0.55)
    nodes = d.row(4, 620, 460)
    for i, b in enumerate(nodes):
        hot = heat if i == 2 else 0
        d.node(c, b, f"shard {i}", load=0.3 + (0.7 * heat if i == 2 else 0), alpha=a, hot=hot)
        names = ["u:12", "@celebrity", "u:88"] if i == 2 else ["u:4", "u:51", "u:9"]
        for j, n in enumerate(names):
            col = C.BAD if n == "@celebrity" else C.ACCENT
            d.chip(c, b.cx, b.y + 115 + j * 105, n, col, a, size=22)
            if i == 2 and n != "@celebrity":
                d.label(c, "slow", b.cx, b.y + 168 + j * 105, C.BAD, 26, d.seg(p, 0.55, 0.65), kind="bold")
    d.label(c, "p99 latency ↑ for everyone on shard 2", 540, 1180, C.BAD, 36, d.seg(p, 0.55, 0.7), kind="bold")


def h_detect(c, p):
    a = d.seg(p, 0, 0.12)
    d.table(c, Box(80, 480, 920, 560), ["key", "req/s", "shard"],
            [["@celebrity", "48,000", "2"], ["u:1182", "310", "0"], ["u:77", "290", "3"],
             ["u:5120", "275", "1"], ["u:904", "260", "2"]],
            alpha=a, size=34, highlight={0}, hl_color=C.BAD, shown=max(0.01, d.seg(p, 0.05, 0.5)))
    d.text(c, "top keys by load", 100, 1085, d.font("mono", 28), C.MUTED, a)
    d.chip(c, 540, 1170, "alert: key > 50× median", C.WARN, d.seg(p, 0.6, 0.72), size=30)


def h_dedicated(c, p):
    a = d.seg(p, 0, 0.12)
    move = d.seg(p, 0.3, 0.65)
    nodes = d.row(4, 520, 380)
    for i, b in enumerate(nodes):
        hot = (1 - move) if i == 2 else 0
        d.node(c, b, f"shard {i}", load=(1 - 0.65 * move) if i == 2 else 0.35, alpha=a, hot=hot)
    ded = Box(290, 1000, 500, 220)
    s = d.seg(p, 0.12, 0.25)
    d.node(c, ded, "dedicated shard", alpha=s, color=C.GOOD, load=0.8 * move)
    src = nodes[2]
    d.chip(c, d.lerp(src.cx, ded.cx, move), d.lerp(src.y + 200, ded.y + 120, move), "@celebrity", C.BAD, a, size=28)


def h_split(c, p):
    a = d.seg(p, 0, 0.12)
    split = d.seg(p, 0.15, 0.45)
    d.chip(c, 540, 500, "likes:post42", C.BAD, a * (1 - split * 0.7), size=32)
    nodes = d.row(4, 720, 330)
    for i, b in enumerate(nodes):
        d.node(c, b, f"shard {i}", alpha=a, load=0.4 * split + 0.15)
    for k in range(8):
        b = nodes[k % 4]
        tx, ty = b.cx, b.y + 120 + (k // 4) * 70
        d.chip(c, d.lerp(540, tx, split), d.lerp(500, ty, split), f"#{k}", C.WARN, a * (split > 0.02), size=26)
    m = d.seg(p, 0.6, 0.8)
    for b in nodes:
        d.arrow(c, b.cx, b.bottom + 6, 540, 1140, C.GOOD, m, 4, 16)
    d.chip(c, 540, 1185, "read: SUM(#0..#7)", C.GOOD, d.seg(p, 0.75, 0.85), size=30)


HOT_SHARDS = Reel(
    slug="hot-shards-dedicated-shards",
    part=4,
    title="Hot shards and dedicated shards",
    hook="One *celebrity account* can melt a whole shard.",
    beats=[
        Beat("Even with a good key, a few *whales* get 1,000× more traffic.", h_whale),
        Beat("Their shard overloads, and *every neighbor* on it gets slow.", h_neighbors),
        Beat("Detect it: track load *per key* and *per partition*, not only per server.", h_detect),
        Beat("Fix 1: move the whale to a *dedicated shard*.", h_dedicated),
        Beat("Fix 2: *split* a hot key into key#0 … key#7, and merge on read.", h_split),
    ],
    takeaway="Expect skew. *Measure heat*, *isolate whales*, *split hot keys*.",
    description=(
        "Real traffic is never uniform. A single tenant, celebrity or viral post can overload "
        "the shard it lives on — and hurt everyone else on that shard.\n\n"
        "• Monitor load per key and per partition, not just per node.\n"
        "• Move whales to dedicated shards (easy with a partition map — see Part 3).\n"
        "• For write-hot counters, split the key into N sub-keys and sum on read.\n\n"
        "Have you been paged by a hot shard? What was the culprit?"
    ),
    hashtags=COMMON_TAGS + ["#hotspot", "#multitenancy"],
)

REELS = [SHARD_KEY, COLOCATION, MAPPING, HOT_SHARDS]
