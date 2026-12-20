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


RUNTIME_PREFIX = "app-"  # tools/build.py: the single-file app unpacks to <cache>/app-<version>


def remove_old_runtimes(runtime_dir: Path) -> list[Path]:
    """The single-file app unpacks itself once per version into the user's
    cache. After an update, remove the folders of the other versions so they
    don't pile up. Only touches siblings named app-<something>."""
    runtime_dir = Path(runtime_dir)
    if not runtime_dir.name.startswith(RUNTIME_PREFIX) or not runtime_dir.parent.is_dir():
        return []
    removed = []
    for old in runtime_dir.parent.glob(RUNTIME_PREFIX + "*"):
        if old.is_dir() and not old.is_symlink() and old != runtime_dir:
            shutil.rmtree(old, ignore_errors=True)  # a copy still running on Windows just stays
            removed.append(old)
    return removed


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"
