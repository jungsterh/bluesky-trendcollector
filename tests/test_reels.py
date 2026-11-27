"""Reel scripts, rendering and the Instagram client (no network)."""

import io
import json
import urllib.error

import numpy as np
import pytest

from reelmaker.__main__ import next_unposted
from reelmaker.audio import SR, soundtrack
from reelmaker.draw import _tokens
from reelmaker.instagram import InstagramClient, InstagramError, check_public_video
from reelmaker.render import duration, frame_rgb, segments
from reelmaker.topics import SERIES, by_slug, caption, next_title


# ------------------------------------------------------------ content
def test_series_is_complete_and_ordered():
    assert [r.part for r in SERIES] == list(range(1, 9))
    assert len({r.slug for r in SERIES}) == 8
    assert len({r.marker for r in SERIES}) == 8


@pytest.mark.parametrize("reel", SERIES, ids=lambda r: r.slug)
def test_reel_fits_instagram_rules(reel):
    # 5-90 s and 9:16 are needed for the Reels tab; captions max 2,200 chars, 30 hashtags.
    assert 5 <= duration(reel) <= 90
    text = caption(reel)
    assert len(text) <= 2200
    assert reel.marker in text
    assert 1 <= len(reel.hashtags) <= 30 and all(t.startswith("#") and " " not in t for t in reel.hashtags)
    for beat in reel.beats:
        assert beat.caption.count("*") % 2 == 0, beat.caption
    assert reel.hook.count("*") % 2 == 0 and reel.takeaway.count("*") % 2 == 0


@pytest.mark.parametrize("reel", SERIES, ids=lambda r: r.slug)
def test_every_section_draws(reel):
    for seg in segments(reel):
        for frac in (0.0, 0.5, 0.99):
            frame = frame_rgb(reel, seg.start + seg.seconds * frac, next_title(reel))
            assert frame.shape == (1920, 1080, 3) and frame.dtype == np.uint8
        assert frame.std() > 5  # not a blank frame


def test_last_part_has_no_next():
    assert next_title(SERIES[-1]) is None
    assert "Next:" not in caption(SERIES[-1])
    assert "Next: Data colocation" in caption(SERIES[0])


def test_highlight_tokens():
    assert _tokens("key: *created_at*. ok") == [[("key:", False)], [("created_at", True), (".", False)], [("ok", False)]]
    assert _tokens("*two words*!") == [[("two", True)], [("words", True), ("!", False)]]


def test_soundtrack():
    audio = soundtrack(10.0, [3.5, 7.0])
    assert audio.shape == (10 * SR, 2) and audio.dtype == np.float32
    assert 0.3 < np.abs(audio).max() <= 0.36


def test_next_unposted():
    assert next_unposted([]) == "shard-key-selection"
    assert next_unposted([caption(SERIES[0]), "unrelated post"]) == "data-colocation"
    assert next_unposted([caption(r) for r in SERIES]) is None


# ------------------------------------------------------------ Instagram client
class FakeResponse(io.BytesIO):
    def __init__(self, body, status=200, headers=None):
        super().__init__(json.dumps(body).encode() if not isinstance(body, bytes) else body)
        self.status = status
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, req, timeout=None):
        self.requests.append(req)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_publish_flow_sends_the_documented_calls():
    opener = FakeOpener([
        FakeResponse({"id": "C1"}),
        FakeResponse({"status_code": "IN_PROGRESS"}),
        FakeResponse({"status_code": "FINISHED"}),
        FakeResponse({"id": "M1"}),
        FakeResponse({"permalink": "https://www.instagram.com/reel/abc/"}),
    ])
    client = InstagramClient("17841400000000000", "TOKEN", "v27.0", opener=opener)

    container = client.create_reel("https://x.github.io/reels/01.mp4", "caption text", 1500)
    client.wait_until_ready(container, sleep=lambda _s: None)
    result = client.publish(container)

    assert (container, result.media_id, result.permalink) == ("C1", "M1", "https://www.instagram.com/reel/abc/")
    create = opener.requests[0]
    assert create.full_url == "https://graph.instagram.com/v27.0/17841400000000000/media"
    assert create.get_method() == "POST"
    assert create.headers["Authorization"] == "Bearer TOKEN"
    body = dict(p.split("=", 1) for p in create.data.decode().split("&"))
    assert body["media_type"] == "REELS" and body["thumb_offset"] == "1500" and body["share_to_feed"] == "true"
    assert "status_code" in opener.requests[1].full_url
    assert opener.requests[3].full_url.endswith("/media_publish")
    assert b"creation_id=C1" in opener.requests[3].data


def test_wait_raises_on_error_status():
    opener = FakeOpener([FakeResponse({"status_code": "ERROR", "status": "Error: video format"})])
    client = InstagramClient("1", "T", opener=opener)
    with pytest.raises(InstagramError, match="ERROR"):
        client.wait_until_ready("C1", sleep=lambda _s: None)


def test_api_error_is_parsed():
    err = urllib.error.HTTPError("u", 400, "Bad Request", {}, io.BytesIO(json.dumps(
        {"error": {"message": "Invalid parameter", "code": 100, "error_subcode": 2207026}}).encode()))
    client = InstagramClient("1", "T", opener=FakeOpener([err]))
    with pytest.raises(InstagramError) as info:
        client.create_reel("https://x/v.mp4", "c")
    assert info.value.code == 100 and info.value.subcode == 2207026
    assert "Invalid parameter" in str(info.value)


def test_check_public_video():
    check_public_video("https://x/v.mp4", FakeOpener([FakeResponse(b"", headers={"Content-Type": "video/mp4"})]))
    with pytest.raises(InstagramError, match="Content-Type"):
        check_public_video("https://x/v.mp4", FakeOpener([FakeResponse(b"", headers={"Content-Type": "text/html"})]))
    with pytest.raises(InstagramError, match="404"):
        check_public_video("https://x/v.mp4", FakeOpener([urllib.error.HTTPError("u", 404, "nf", {}, None)]))


def test_from_env_requires_credentials(monkeypatch):
    monkeypatch.delenv("IG_USER_ID", raising=False)
    monkeypatch.delenv("IG_ACCESS_TOKEN", raising=False)
    with pytest.raises(InstagramError, match="IG_USER_ID"):
        InstagramClient.from_env()


def test_by_slug_unknown():
    with pytest.raises(KeyError):
        by_slug("nope")
