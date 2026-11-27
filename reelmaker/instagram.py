"""Publish Reels with the Instagram API with Instagram Login (graph.instagram.com).

Needs an Instagram professional account (Business or Creator) and a user
access token with instagram_business_basic + instagram_business_content_publish.

Flow (from Meta's Content Publishing guide):
1. POST /<IG_ID>/media           media_type=REELS, video_url=<public URL>  -> container id
2. GET  /<CONTAINER_ID>?fields=status_code   until FINISHED (or ERROR / EXPIRED)
3. POST /<IG_ID>/media_publish   creation_id=<container id>                -> media id

Instagram downloads the video from video_url, so the file must be on a public
HTTPS server when step 1 runs.
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

log = logging.getLogger(__name__)

HOST = "https://graph.instagram.com"
DEFAULT_VERSION = "v27.0"  # version used in Meta's current examples; override with IG_API_VERSION


class InstagramError(RuntimeError):
    def __init__(self, message: str, code: int | None = None, subcode: int | None = None):
        super().__init__(message)
        self.code = code
        self.subcode = subcode


@dataclass
class Published:
    media_id: str
    permalink: str | None


class InstagramClient:
    def __init__(self, user_id: str, token: str, version: str = DEFAULT_VERSION, opener=None):
        self.user_id = user_id
        self.token = token
        self.version = version
        self._open = opener or urllib.request.urlopen

    @classmethod
    def from_env(cls) -> "InstagramClient":
        missing = [k for k in ("IG_USER_ID", "IG_ACCESS_TOKEN") if not os.getenv(k)]
        if missing:
            raise InstagramError(f"missing environment variables: {', '.join(missing)}")
        return cls(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"],
                   os.getenv("IG_API_VERSION", DEFAULT_VERSION))

    # ------------------------------------------------------------ HTTP
    def _call(self, method: str, path: str, params: dict | None = None) -> dict:
        url = f"{HOST}/{self.version}/{path.lstrip('/')}"
        data = None
        params = {k: v for k, v in (params or {}).items() if v is not None}
        if method == "GET":
            if params:
                url += "?" + urllib.parse.urlencode(params)
        else:
            data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"Authorization": f"Bearer {self.token}"})
        try:
            with self._open(req, timeout=60) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as exc:
            body = exc.read()
            try:
                err = json.loads(body).get("error", {})
            except ValueError:
                err = {"message": body.decode(errors="replace")[:300]}
            raise InstagramError(
                f"{method} {path}: {err.get('message', exc.reason)}",
                err.get("code"), err.get("error_subcode"),
            ) from exc

    # ------------------------------------------------------------ API
    def me(self) -> dict:
        return self._call("GET", "me", {"fields": "user_id,username,account_type"})

    def publishing_limit(self) -> dict:
        data = self._call("GET", f"{self.user_id}/content_publishing_limit", {"fields": "quota_usage,config"})
        return (data.get("data") or [{}])[0]

    def recent_captions(self, limit: int = 50) -> list[str]:
        data = self._call("GET", f"{self.user_id}/media", {"fields": "caption", "limit": limit})
        return [m.get("caption") or "" for m in data.get("data", [])]

    def create_reel(self, video_url: str, caption: str, thumb_offset_ms: int | None = None,
                    share_to_feed: bool = True) -> str:
        data = self._call("POST", f"{self.user_id}/media", {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true" if share_to_feed else "false",
            "thumb_offset": thumb_offset_ms,
        })
        if "id" not in data:
            raise InstagramError(f"no container id in response: {data}")
        return data["id"]

    def wait_until_ready(self, container_id: str, timeout: float = 600, interval: float = 20,
                         sleep=time.sleep) -> None:
        deadline = time.monotonic() + timeout
        while True:
            data = self._call("GET", container_id, {"fields": "status_code,status"})
            status = data.get("status_code")
            log.info("container %s: %s", container_id, status)
            if status in ("FINISHED", "PUBLISHED"):
                return
            if status in ("ERROR", "EXPIRED"):
                raise InstagramError(f"container {container_id} {status}: {data.get('status')}")
            if time.monotonic() >= deadline:
                raise InstagramError(f"container {container_id} not ready after {timeout:.0f}s (last: {status})")
            sleep(interval)

    def publish(self, container_id: str) -> Published:
        data = self._call("POST", f"{self.user_id}/media_publish", {"creation_id": container_id})
        media_id = data.get("id")
        if not media_id:
            raise InstagramError(f"no media id in response: {data}")
        try:
            link = self._call("GET", media_id, {"fields": "permalink"}).get("permalink")
        except InstagramError:
            link = None
        return Published(media_id, link)

    def refresh_token(self) -> dict:
        """Long-lived tokens last 60 days; refreshing returns a new 60-day token."""
        req = urllib.request.Request(
            f"{HOST}/refresh_access_token?" + urllib.parse.urlencode(
                {"grant_type": "ig_refresh_token", "access_token": self.token}))
        with self._open(req, timeout=60) as resp:
            return json.loads(resp.read())


def check_public_video(url: str, opener=urllib.request.urlopen) -> None:
    """Fail early if Instagram will not be able to download the file."""
    req = urllib.request.Request(url, method="HEAD")
    try:
        with opener(req, timeout=30) as resp:
            ctype = resp.headers.get("Content-Type", "")
            if resp.status != 200:
                raise InstagramError(f"{url} returned HTTP {resp.status}")
    except urllib.error.HTTPError as exc:
        raise InstagramError(f"{url} returned HTTP {exc.code}") from exc
    if not (ctype.startswith("video/") or ctype == "application/octet-stream"):
        raise InstagramError(f"{url} has Content-Type {ctype!r}, expected video/mp4")
