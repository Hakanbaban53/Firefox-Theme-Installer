"""Small HTTP helpers. Everything that downloads takes a `fetch` callable so
tests can run without the network."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

USER_AGENT = "Firefox-Theme-Installer"
TIMEOUT = 20


class DownloadError(RuntimeError):
    pass


class Fetch(Protocol):
    def __call__(self, url: str) -> bytes: ...


ProgressCallback = Callable[[int, int], None]  # (bytes_done, bytes_total or 0)


def _session():
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3 import Retry

    session = requests.Session()
    retry = Retry(total=3, backoff_factor=0.5, status_forcelist=[429, 500, 502, 503, 504])
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.mount("http://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = USER_AGENT
    return session


def fetch_bytes(url: str) -> bytes:
    import requests

    try:
        with _session() as s:
            response = s.get(url, timeout=TIMEOUT)
            response.raise_for_status()
            return response.content
    except requests.RequestException as exc:
        raise DownloadError(f"{url}: {exc}") from exc


def download_to(
    url: str,
    destination: Path,
    progress: ProgressCallback | None = None,
) -> None:
    """Stream a URL to a file, writing to a .part file first so a failed
    download never leaves a half file under the final name."""
    import requests

    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_name(destination.name + ".part")
    try:
        with _session() as s, s.get(url, stream=True, timeout=TIMEOUT) as response:
            response.raise_for_status()
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            with open(part, "wb") as fh:
                for chunk in response.iter_content(chunk_size=65536):
                    if chunk:
                        fh.write(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done, total)
        part.replace(destination)
    except requests.RequestException as exc:
        part.unlink(missing_ok=True)
        raise DownloadError(f"{url}: {exc}") from exc


def is_older_than(path: Path, seconds: float) -> bool:
    try:
        return time.time() - Path(path).stat().st_mtime > seconds
    except FileNotFoundError:
        return True
