"""The "update available" check: is there a newer NEBULA release on GitHub?

It only reads the public list of releases and says what it found. It never
downloads or installs anything, and the only link it hands the screen is a
page under RELEASES_URL. Offline, slow or odd answers end quietly as "no
update", and the check runs in the background, so it never holds up play.
"""

import json
import os
import re
import threading
import urllib.request
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from game.version import VERSION

RELEASES_URL = "https://github.com/NIS-123-IAM/NEBULA/releases"
RELEASES_API = "https://api.github.com/repos/NIS-123-IAM/NEBULA/releases?per_page=20"
# For tests: read the release list from this file instead of GitHub.
FEED_ENV = "NEBULA_RELEASES_FEED"
TIMEOUT_SECONDS = 3.0
MAX_REPLY_BYTES = 512 * 1024
# Sent to GitHub, which requires one; nothing about the player.
USER_AGENT = "NEBULA-update-check"

_VERSION_PATTERN = re.compile(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?:-b(\d{1,4}))?")


def parse_version(text: Any) -> tuple[int, int, int, int, int] | None:
    """A comparable key for "1.2.3" or "1.2.3-b4" (a leading "v" is allowed); None if it isn't one.

    A playtest build comes before the release with the same number.
    """
    if not isinstance(text, str):
        return None
    match = _VERSION_PATTERN.fullmatch(text.strip())
    if match is None:
        return None
    major, minor, patch, beta = match.groups()
    return (int(major), int(minor), int(patch), 0 if beta is not None else 1, int(beta or 0))


def is_newer(candidate: Any, current: str = VERSION) -> bool:
    new, old = parse_version(candidate), parse_version(current)
    return new is not None and old is not None and new > old


def safe_release_url(url: Any) -> str | None:
    """The link if it is a page under RELEASES_URL, else None."""
    if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 or c in "%\\" for c in url):
        return None
    parts = urlsplit(url)
    base = urlsplit(RELEASES_URL)
    if (parts.scheme, parts.netloc) != (base.scheme, base.netloc) or parts.query or parts.fragment:
        return None
    if parts.username or parts.password or parts.port:
        return None
    if parts.path != base.path and not parts.path.startswith(base.path + "/"):
        return None
    if any(segment in ("", ".", "..") for segment in parts.path[len(base.path):].split("/")[1:]):
        return None
    return url


def newest_release(releases: Any, current: str = VERSION) -> dict[str, str] | None:
    """The newest published release above current, with a safe link; None if there isn't one."""
    if not isinstance(releases, list):
        return None
    best = None
    for release in releases:
        if not isinstance(release, dict) or release.get("draft"):
            continue
        tag = release.get("tag_name")
        key = parse_version(tag)
        if key is None or not is_newer(tag, current):
            continue
        if best is None or key > best[0]:
            url = safe_release_url(release.get("html_url")) or RELEASES_URL
            best = (key, {"version": tag.strip().lstrip("v"), "url": url})
    return best[1] if best else None


def fetch_releases(feed: str | None = None, timeout: float = TIMEOUT_SECONDS) -> Any:
    """The release list from GitHub (or from a test file); raises on any failure."""
    if feed:
        return json.loads(Path(feed).read_text(encoding="utf-8"))
    request = urllib.request.Request(RELEASES_API, headers={
        "User-Agent": USER_AGENT, "Accept": "application/vnd.github+json",
    })
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        data = reply.read(MAX_REPLY_BYTES + 1)
    if len(data) > MAX_REPLY_BYTES:
        raise ValueError("The release list is too large.")
    return json.loads(data.decode("utf-8"))


class UpdateCheck:
    """One background check per run, started when the screen asks for it."""

    def __init__(self, fetch: Callable[[], Any] | None = None, current: str = VERSION) -> None:
        if fetch is None:
            feed = os.environ.get(FEED_ENV)
            fetch = lambda: fetch_releases(feed)  # noqa: E731
        self._fetch = fetch
        self._current = current
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._found: dict[str, str] | None = None
        self._done = False

    def start(self) -> None:
        with self._lock:
            if self._thread is not None:
                return
            self._thread = threading.Thread(target=self._run, name="update-check", daemon=True)
            self._thread.start()

    def _run(self) -> None:
        try:
            found = newest_release(self._fetch(), self._current)
        except Exception:
            # Offline, blocked, slow or strange: no notice, and play goes on.
            found = None
        with self._lock:
            self._found = found
            self._done = True

    def wait(self, timeout: float | None = None) -> None:
        """For tests: wait until the check has finished."""
        if self._thread is not None:
            self._thread.join(timeout)

    def status(self) -> dict[str, Any]:
        with self._lock:
            if self._thread is None:
                return {"state": "off", "available": False}
            if not self._done:
                return {"state": "checking", "available": False}
            if self._found is None:
                return {"state": "done", "available": False}
            return {"state": "done", "available": True, **self._found}
