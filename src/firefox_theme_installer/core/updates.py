"""'Check for updates': compare this version with the latest GitHub release.
Runs only when the user presses the button."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .net import DownloadError, fetch_bytes

REPO = "Hakanbaban53/Firefox-Theme-Installer"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
PROJECT_PAGE = f"https://github.com/{REPO}"
ISSUES_PAGE = f"https://github.com/{REPO}/issues"


@dataclass(frozen=True)
class UpdateInfo:
    latest: str
    url: str
    newer: bool


def parse_version(text: str) -> tuple[int, ...]:
    """'VL3.1.0' or 'v3.1' -> (3, 1, 0). Release tags may carry the
    platform letters used by the build workflow."""
    m = re.search(r"(\d+(?:\.\d+)*)", text or "")
    if not m:
        raise ValueError(f"no version in {text!r}")
    parts = [int(x) for x in m.group(1).split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def check_for_update(current: str, fetch=fetch_bytes) -> UpdateInfo:
    try:
        data = json.loads(fetch(RELEASES_API))
    except (DownloadError, ValueError) as exc:
        raise DownloadError(f"Could not check for updates: {exc}") from exc
    tag = str(data.get("tag_name", ""))
    url = str(data.get("html_url") or RELEASES_PAGE)
    if not url.startswith(f"https://github.com/{REPO}/"):
        url = RELEASES_PAGE
    return UpdateInfo(latest=tag, url=url, newer=parse_version(tag) > parse_version(current))
