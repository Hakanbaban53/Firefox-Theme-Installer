"""A small log file in the cache folder, so a bug report can include it."""

from __future__ import annotations

import logging
import platform as _platform
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_NAME = "firefox_theme_installer"


def setup_logging(cache_dir: Path, version: str) -> Path | None:
    """Log to <cache>/app.log (rotated at 512 KB, 2 backups) and stderr."""
    logger = logging.getLogger(LOG_NAME)
    if logger.handlers:
        return None
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    stream = logging.StreamHandler(sys.stderr)
    stream.setFormatter(fmt)
    stream.setLevel(logging.WARNING)
    logger.addHandler(stream)
    path = Path(cache_dir) / "app.log"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=512 * 1024, backupCount=2, encoding="utf-8")
    except OSError:
        return None
    handler.setFormatter(fmt)
    logger.addHandler(handler)
    logger.info("Firefox Theme Installer %s on %s, Python %s", version, _platform.platform(), _platform.python_version())
    return path


def get_logger(name: str = "") -> logging.Logger:
    return logging.getLogger(f"{LOG_NAME}.{name}" if name else LOG_NAME)
