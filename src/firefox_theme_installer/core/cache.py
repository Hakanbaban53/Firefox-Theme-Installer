"""Size and cleanup of the app's own download cache."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from .platform import PlatformInfo


def dir_size(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                pass
    return total


def download_dirs(info: PlatformInfo) -> list[Path]:
    """Folders that only hold re-downloadable files. Settings, the theme
    list, the log and the script-loader files are left alone."""
    return [info.themes_dir, info.image_cache_dir]


def downloads_size(info: PlatformInfo) -> int:
    return sum(dir_size(p) for p in download_dirs(info) if p.is_dir())


def clear_downloads(info: PlatformInfo) -> int:
    freed = downloads_size(info)
    for p in download_dirs(info):
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
    return freed


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"
