"""The chrome.backup-<date> folders kept next to a profile's chrome folder.

Installing a theme moves the old chrome folder aside as a backup (Settings >
"Back up the old chrome folder"). This module lists those backups and builds
the plans to restore one, back up the current theme by hand, or delete one.
A backup can be pinned so that the "Backups to keep" limit never deletes it.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .catalog import Theme
from .fileops import Plan
from .prefs import merge_user_js

PREFIX = "chrome.backup-"
STAMP = "%Y%m%d-%H%M%S"
PIN_FILE = ".fti-keep"  # inside a backup: never removed by the "keep N" limit
THEME_FILE = "selected_theme_data.json"  # same name the installer writes
PREFS_FILE = ".fti-prefs.js"  # the user.js prefs the theme was installed with


@dataclass(frozen=True)
class Backup:
    path: Path
    created: datetime | None  # from the folder name
    theme: Theme | None  # None: the theme wasn't installed by this app
    has_css: bool  # userChrome.css or userContent.css inside
    pinned: bool

    @property
    def name(self) -> str:
        return self.path.name


def stamp_of(path: Path) -> datetime | None:
    """chrome.backup-20261221-143005 -> datetime; also with a -2 suffix."""
    text = Path(path).name[len(PREFIX):][:15]
    try:
        return datetime.strptime(text, STAMP)
    except ValueError:
        return None


def backup_folders(profile_dir: Path) -> list[Path]:
    """chrome.backup-* folders, oldest first (names hold the date)."""
    profile = Path(profile_dir)
    if not profile.is_dir():
        return []
    return sorted(p for p in profile.glob(PREFIX + "*") if p.is_dir() and not p.is_symlink())


def read_backup(path: Path) -> Backup:
    path = Path(path)
    theme = None
    data = path / THEME_FILE
    if data.is_file():
        try:
            theme = Theme.from_dict(json.loads(data.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            theme = None
    has_css = (path / "userChrome.css").is_file() or (path / "userContent.css").is_file()
    return Backup(path, stamp_of(path), theme, has_css, (path / PIN_FILE).exists())


def list_backups(profile_dir: Path) -> list[Backup]:
    """Every backup of the profile, newest first."""
    return [read_backup(p) for p in reversed(backup_folders(profile_dir))]


def new_backup_path(profile_dir: Path, now: datetime | None = None) -> Path:
    """A free chrome.backup-<date> name (adds -2, -3 ... within one second)."""
    profile = Path(profile_dir)
    base = PREFIX + (now or datetime.now()).strftime(STAMP)
    candidate, n = profile / base, 2
    while candidate.exists():
        candidate = profile / f"{base}-{n}"
        n += 1
    return candidate


def prune(plan: Plan, profile_dir: Path, keep: int, adding: int = 1) -> None:
    """Remove the oldest unpinned backups so that `keep` remain once `adding`
    new ones are made. keep=0 keeps every backup."""
    if keep <= 0:
        return
    unpinned = [p for p in backup_folders(profile_dir) if not (p / PIN_FILE).exists()]
    extra = len(unpinned) + adding - keep
    for old in unpinned[: max(0, extra)]:
        plan.remove(old)


def build_restore_plan(profile_dir: Path, backup: Path, keep_current: bool = True,
                       now: datetime | None = None) -> Plan:
    """Put a backup back as the profile's chrome folder.

    The chrome folder in use is kept as a new backup first (or removed when
    keep_current is False), so a restore can always be undone. The number of
    backups stays the same: one comes out, one goes in. When the backup
    remembers the prefs its theme needed, user.js gets those again."""
    plan = Plan()
    profile = Path(profile_dir)
    chrome = profile / "chrome"
    backup = Path(backup)
    if backup.parent != profile or not backup.name.startswith(PREFIX) or not backup.is_dir():
        raise ValueError(f"not a backup of this profile: {backup}")
    if chrome.exists():
        if keep_current:
            plan.move(chrome, new_backup_path(profile, now))
        else:
            plan.remove(chrome)
    plan.move(backup, chrome)
    if (backup / PIN_FILE).exists():  # the pin belongs to the backup, not the restored theme
        plan.remove(chrome / PIN_FILE)
    saved = backup / PREFS_FILE
    if saved.is_file():
        user_js = profile / "user.js"
        existing = user_js.read_text(encoding="utf-8", errors="replace") if user_js.is_file() else ""
        prefs = saved.read_text(encoding="utf-8", errors="replace").splitlines()
        plan.write_text(user_js, merge_user_js(existing, prefs))
    return plan


def build_backup_plan(profile_dir: Path, keep: int = 0, now: datetime | None = None) -> Plan:
    """Copy the current chrome folder to a new backup (nothing else changes)."""
    plan = Plan()
    profile = Path(profile_dir)
    chrome = profile / "chrome"
    if chrome.is_dir():
        prune(plan, profile, keep)
        plan.copy_tree(chrome, new_backup_path(profile, now))
    return plan


def build_delete_plan(profile_dir: Path, backups: list[Path]) -> Plan:
    plan = Plan()
    profile = Path(profile_dir)
    for b in backups:
        b = Path(b)
        if b.parent == profile and b.name.startswith(PREFIX):
            plan.remove(b)
    return plan


def set_pinned(backup: Path, pinned: bool) -> None:
    marker = Path(backup) / PIN_FILE
    if pinned:
        marker.write_text("Kept by Firefox Theme Installer: the 'Backups to keep' limit skips this folder.\n",
                          encoding="utf-8")
    elif marker.exists():
        marker.unlink()


def folder_size(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                pass
    return total
