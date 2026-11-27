"""Command line.

    python -m reelmaker list
    python -m reelmaker render --topic shard-key-selection      # or --topic all
    python -m reelmaker next                                      # next part not yet posted
    python -m reelmaker publish --topic SLUG --video-url URL      # needs IG_USER_ID, IG_ACCESS_TOKEN
    python -m reelmaker whoami                                    # check the token
    python -m reelmaker refresh-token                             # get a new 60-day token
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .topics import SERIES, by_slug, caption, next_title

THUMB_OFFSET_MS = 1500  # cover frame: the hook card


def cmd_list(_args) -> int:
    from .render import duration

    for r in SERIES:
        print(f"{r.part}  {r.slug:42s} {duration(r):5.1f}s  {r.title}")
    return 0


def cmd_render(args) -> int:
    from .render import contact_sheet, render

    reels = SERIES if args.topic == "all" else [by_slug(args.topic)]
    out = Path(args.out)
    for r in reels:
        video = render(r, out / f"{r.part:02d}-{r.slug}.mp4", next_title(r))
        (out / f"{r.part:02d}-{r.slug}.caption.txt").write_text(caption(r))
        contact_sheet(r, out / f"{r.part:02d}-{r.slug}.sheet.png", next_title(r))
        print(video)
    return 0


def next_unposted(captions: list[str]) -> str | None:
    posted = "\n".join(captions)
    for r in SERIES:
        if r.marker not in posted:
            return r.slug
    return None


def cmd_next(_args) -> int:
    from .instagram import InstagramClient, InstagramError

    try:
        captions = InstagramClient.from_env().recent_captions()
    except InstagramError as exc:
        print(f"warning: {exc}; assuming nothing is posted yet", file=sys.stderr)
        captions = []
    slug = next_unposted(captions)
    if not slug:
        print("all parts are posted", file=sys.stderr)
        return 1
    print(slug)
    return 0


def cmd_publish(args) -> int:
    from .instagram import InstagramClient, check_public_video

    reel = by_slug(args.topic)
    text = caption(reel)
    if args.dry_run:
        print(f"would publish {args.video_url}\n---\n{text}")
        return 0
    check_public_video(args.video_url)
    client = InstagramClient.from_env()
    if not args.force and reel.marker in "\n".join(client.recent_captions()):
        print(f"{reel.marker} is already on the account; use --force to post again", file=sys.stderr)
        return 1
    limit = client.publishing_limit()
    logging.info("publishing limit: %s", limit)
    container = client.create_reel(args.video_url, text, THUMB_OFFSET_MS)
    logging.info("container %s created; waiting for Instagram to process the video", container)
    client.wait_until_ready(container)
    result = client.publish(container)
    print(json.dumps({"media_id": result.media_id, "permalink": result.permalink}))
    return 0


def cmd_whoami(_args) -> int:
    from .instagram import InstagramClient

    client = InstagramClient.from_env()
    print(json.dumps({"me": client.me(), "publishing_limit": client.publishing_limit()}, indent=2))
    return 0


def cmd_refresh(_args) -> int:
    from .instagram import InstagramClient

    data = InstagramClient.from_env().refresh_token()
    print(f"new token expires in {data.get('expires_in', 0) // 86400} days. "
          "Save it as the IG_ACCESS_TOKEN secret:")
    print(data.get("access_token", ""))
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="python -m reelmaker")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    r = sub.add_parser("render")
    r.add_argument("--topic", default="all", help="slug or 'all'")
    r.add_argument("--out", default="out/reels")
    r.set_defaults(fn=cmd_render)
    sub.add_parser("next").set_defaults(fn=cmd_next)
    p = sub.add_parser("publish")
    p.add_argument("--topic", required=True)
    p.add_argument("--video-url", required=True)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true", help="post even if this part is already on the account")
    p.set_defaults(fn=cmd_publish)
    sub.add_parser("whoami").set_defaults(fn=cmd_whoami)
    sub.add_parser("refresh-token").set_defaults(fn=cmd_refresh)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
