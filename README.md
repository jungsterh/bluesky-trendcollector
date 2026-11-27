# bluesky-trendcollector

Finds the Bluesky topics that grow fastest **now**. It reads Bluesky's public
data (no login needed), sends it through Kafka, stores it in PostgreSQL, and
ranks topics with SQL.

```mermaid
flowchart LR
    J[Jetstream firehose<br/>all new posts] --> F[firehose.py<br/>keeps posts with hashtags]
    T[getTrends API<br/>official trends] --> P[trends_poller.py<br/>every 5 min]
    F -- "bsky.posts" --> K[(Kafka)]
    P -- "bsky.trends" --> K
    K --> C[consumer.py]
    C -- "1. INSERT ... ON CONFLICT DO NOTHING<br/>2. COMMIT" --> DB[(PostgreSQL)]
    C -. "3. commit offsets (ack)" .-> K
    DB --> Q[top.py<br/>rising_hashtags()<br/>rising_official_trends()]
```

## Data sources

| Source | What it gives | Login |
|---|---|---|
| Jetstream `wss://jetstream2.us-east.bsky.network/subscribe` | Every new post, live, as JSON | No |
| `app.bsky.unspecced.getTrends` on `public.api.bsky.app` | Bluesky's own trend list: topic, post count, start time, status (`hot`), category | No |

Only posts with hashtags go to Kafka. **No post text is stored**: only the post
URI, author DID, time, languages and hashtags.

## What "quickly increasing" means

**Hashtags** (`rising_hashtags()` in `sql/rising.sql`):

```
recent   = posts with the tag in the last 30 min
baseline = posts with the tag in the 3 h before that
expected = baseline * (30 min / 3 h)
growth   = (recent + 1) / (expected + 1)
```

A tag with steady high volume has growth ≈ 1. A tag that jumps from 2 to 30
posts has growth ≈ 23. A tag needs at least 5 different authors in the
recent window, so one account cannot push a tag up. Times come from
Jetstream (when the network saw the post), not from the client's `createdAt`,
which can be faked.

**Official trends** (`rising_official_trends()`): posts gained per hour,
newest poll compared with the oldest poll in the last hour.

**Live mode** (`top --live`): no history needed. It ranks the current official
list by `postCount / hours since startedAt`.

## Acknowledgement and storage

Same pattern for both topics:

1. The producers use `acks=all` + idempotence. The broker confirms each message
   only after all replicas have it.
2. The consumer has auto-commit off. For each batch it opens one transaction,
   inserts with `ON CONFLICT DO NOTHING`, and commits.
3. Then, and only then, it commits the Kafka offsets. This is the acknowledgement.

| Failure | Result |
|---|---|
| Crash before DB commit | Rollback, no ack, Kafka redelivers |
| Crash after DB commit, before ack | Kafka redelivers, primary key conflict → no duplicates |
| Jetstream disconnect | Reconnect with cursor 5 s back; repeats are ignored |
| Bad message | Row in `dead_letters`, acknowledged, partition not blocked |
| Database down | Rollback, rewind to batch start, retry with backoff |

## Run it

```bash
docker compose up -d --build        # Kafka, PostgreSQL, firehose, poller, consumer
docker compose logs -f firehose consumer
docker compose run --rm top         # top 10 (needs ~3.5 h of data for a full baseline)
docker compose run --rm top python -m trendcollector.top --recent 10m --baseline 30m
docker compose run --rm top python -m trendcollector.top --live   # right now, no history
```

Without Docker: `pip install -r requirements.txt`, then run
`python -m trendcollector.firehose`, `python -m trendcollector.trends_poller`,
`python -m trendcollector.consumer` and `python -m trendcollector.top`.

## Run it on GitHub (no server needed)

- `ci.yml`: on every push, runs all tests with real Kafka and PostgreSQL.
- `live-top10.yml`: collects from the real Bluesky network for 20 minutes
  (you can change this) and writes the top 10 to the job summary. Start it from
  **Actions → live top 10 → Run workflow**. It also runs every 6 hours.

## Tests

```bash
pip install -r requirements-dev.txt
docker compose up -d postgres kafka
DATABASE_URL=postgresql://app:app@localhost:5432/trends_test KAFKA_BOOTSTRAP=localhost:9092 pytest
```

Without `KAFKA_BOOTSTRAP`, the real-Kafka test is skipped. The other tests use
an in-memory Kafka fake and a real PostgreSQL.

## Instagram reels: Sharding 101

`reelmaker/` makes an 8-part series of 38–45 second vertical videos about
sharding, and publishes them to Instagram.

| Part | Topic |
|---|---|
| 1 | Shard key selection |
| 2 | Data colocation |
| 3 | Logical and physical partition mapping |
| 4 | Hot shards and dedicated shards |
| 5 | Sequence counter contention |
| 6 | Micro-batching and buffer management |
| 7 | Cross-shard user-to-conversation mapping |
| 8 | Denormalization and write amplification |

- **Drawing:** [skia-python](https://github.com/kyamagu/skia-python) draws each
  1080×1920 frame (animated diagrams, captions, progress bar).
- **Video:** [MoviePy](https://github.com/Zulko/moviepy) assembles the frames and
  the audio into an MP4 (H.264 High, 30 fps, AAC 48 kHz stereo, `+faststart`).
- **Audio:** an original pad and section ticks, synthesized with NumPy. There is
  no third-party music.
- **Fonts:** Fira Sans (OFL) and DejaVu Sans Mono, bundled with their licenses.

```bash
pip install -r requirements-reels.txt
python -m reelmaker list
python -m reelmaker render --topic shard-key-selection   # -> out/reels/*.mp4, caption, frame sheet
python -m reelmaker render --topic all
```

To change a reel, edit its script in `reelmaker/topics_1.py` or `topics_2.py`.
Each beat is a caption plus a small drawing function. `*word*` highlights a word.

Publishing uses the Instagram API with Instagram Login and the
`.github/workflows/reels.yml` workflow. See **[docs/INSTAGRAM_SETUP.md](docs/INSTAGRAM_SETUP.md)**.

## Configuration

| Variable | Default |
|---|---|
| `KAFKA_BOOTSTRAP` | `localhost:9092` |
| `POSTS_TOPIC` / `TRENDS_TOPIC` | `bsky.posts` / `bsky.trends` |
| `TOPIC_PARTITIONS` | `3` |
| `CONSUMER_GROUP` | `bsky-trend-writer` |
| `DATABASE_URL` | `postgresql://app:app@localhost:5432/trends` |
| `JETSTREAM_URL` | `wss://jetstream2.us-east.bsky.network/subscribe` |
| `TRENDS_URL` | `https://public.api.bsky.app/xrpc/app.bsky.unspecced.getTrends` |

## Useful SQL

```sql
SELECT * FROM rising_hashtags();                                   -- defaults: 30 min vs 3 h, top 10
SELECT * FROM rising_hashtags(now(), '10 minutes', '1 hour', 3, 20);
SELECT * FROM rising_official_trends();
SELECT tag, count(*) FROM post_hashtags
WHERE seen_at > now() - interval '1 hour' GROUP BY tag ORDER BY 2 DESC LIMIT 10;  -- biggest, not fastest
```
