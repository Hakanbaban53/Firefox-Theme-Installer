"""Theme screenshot cache."""

from __future__ import annotations

import hashlib
from pathlib import Path

from .net import DownloadError, fetch_bytes, is_older_than

IMAGE_MAX_AGE = 24 * 3600


def cached_image(url: str | None, cache_dir: Path, fetch=fetch_bytes, max_age: float = IMAGE_MAX_AGE) -> bytes | None:
    """Bytes of the image at `url`, from cache when fresh. Keyed by URL hash
    (the old code keyed by title and always saved as .webp)."""
    if not url:
        return None
    cache_dir = Path(cache_dir)
    path = cache_dir / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".img")
    if not is_older_than(path, max_age):
        try:
            return path.read_bytes()
        except OSError:
            pass
    try:
        data = fetch(url)
    except DownloadError:
        return path.read_bytes() if path.is_file() else None
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except OSError:
        pass
    return data
