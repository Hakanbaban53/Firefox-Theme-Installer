"""Saved user settings (settings.json)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import ClassVar

from .i18n import FALLBACK, LANGUAGES, system_language


class Settings:
    """settings.json in the cache folder. Unknown or hand-broken values fall back to DEFAULTS."""

    DEFAULTS: ClassVar[dict] = {
        "theme_mode": "system",   # system | light | dark
        "backup_chrome": True,    # keep the old chrome folder as chrome.backup-<date>
        "keep_backups": 0,        # how many of those to keep, 0 = all
        "csl_default": False,     # Custom Script Loader switch starts on
        "confirm_exit": True,
        "window_size": None,      # [width, height]
        "picker_sort": "store",   # theme list order: store | updated | stars | title
    }

    def __init__(self, path: Path):
        self.path = Path(path)
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(self.data, dict):
                self.data = {}
        except (OSError, ValueError):
            self.data = {}

    def get(self, key: str):
        value = self.data.get(key, self.DEFAULTS.get(key))
        default = self.DEFAULTS.get(key)
        # ignore hand-edited values of the wrong type (True is an int in Python)
        if default is not None and type(value) is not type(default):
            return default
        return value

    def set(self, key: str, value) -> None:
        self.data[key] = value
        self.save()

    def language(self, env=None) -> str:
        saved = self.data.get("language")
        if saved in LANGUAGES:
            return saved
        return system_language(env) or FALLBACK

    def set_language(self, code: str) -> None:
        if code not in LANGUAGES:
            raise ValueError(code)
        self.data["language"] = code
        self.save()

    def save(self) -> None:
        # write a temp file and swap it in, so a crash never leaves half a file
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
