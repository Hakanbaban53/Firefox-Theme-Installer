"""Build install and remove plans for a Firefox profile."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .autoconfig import APP_TARGETS, PROFILE_FILE
from .catalog import Theme
from .downloader import is_junk
from .fileops import Plan

SELECTED_THEME_FILE = "selected_theme_data.json"
USER_JS_BACKUP = "user.js.fti-backup"
BLOCK_START = "// >>> Firefox Theme Installer >>>"
BLOCK_END = "// <<< Firefox Theme Installer <<<"

# Without this pref Firefox ignores userChrome.css entirely.
ESSENTIAL_PREFS = [
    'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);',
    'user_pref("svg.context-properties.content.enabled", true);',
]

_PREF_RE = re.compile(r'^\s*user_pref\(\s*"([^"]+)"\s*,\s*(.+?)\s*\)\s*;', re.M)


def parse_prefs(text: str) -> dict[str, str]:
    """{pref name: raw value} for every user_pref line; last one wins."""
    return {m.group(1): m.group(2) for m in _PREF_RE.finditer(text or "")}


def pref_lines(text: str) -> list[str]:
    return [f'user_pref("{k}", {v});' for k, v in parse_prefs(text).items()]


def strip_block(text: str) -> str:
    """Remove the block this app added to user.js earlier."""
    pattern = re.compile(re.escape(BLOCK_START) + r".*?" + re.escape(BLOCK_END) + r"\n?", re.S)
    return pattern.sub("", text or "")


def merge_user_js(existing: str, prefs: list[str]) -> str:
    """Keep the user's own user.js and append (or refresh) our block with the
    prefs the theme needs. The old app overwrote user.js instead."""
    base = strip_block(existing or "")
    current = parse_prefs(base)
    wanted = {}
    for line in prefs:
        for name, value in parse_prefs(line).items():
            if current.get(name) != value:
                wanted[name] = value
    if not wanted:
        return base
    block = [BLOCK_START] + [f'user_pref("{k}", {v});' for k, v in wanted.items()] + [BLOCK_END]
    if base and not base.endswith("\n"):
        base += "\n"
    return base + "\n".join(block) + "\n"


@dataclass(frozen=True)
class InstallOptions:
    theme_dir: Path
    profile_dir: Path
    app_dir: Path | None = None
    autoconfig_dir: Path | None = None
    use_script_loader: bool = False
    theme: Theme | None = None
    theme_user_js: Path | None = None
    backup_existing: bool = True
    keep_backups: int = 0  # 0 = keep every chrome.backup-* folder


def list_backups(profile_dir: Path) -> list[Path]:
    """chrome.backup-* folders, oldest first (names hold the date)."""
    return sorted(p for p in Path(profile_dir).glob("chrome.backup-*") if p.is_dir())


def collect_prefs(opts: InstallOptions) -> list[str]:
    prefs = list(ESSENTIAL_PREFS)
    if opts.theme_user_js and Path(opts.theme_user_js).is_file():
        prefs += pref_lines(Path(opts.theme_user_js).read_text(encoding="utf-8", errors="replace"))
    if opts.use_script_loader and opts.autoconfig_dir:
        loader_js = Path(opts.autoconfig_dir) / PROFILE_FILE
        if loader_js.is_file():
            prefs += pref_lines(loader_js.read_text(encoding="utf-8", errors="replace"))
    return prefs


def build_install_plan(opts: InstallOptions, now: datetime | None = None) -> Plan:
    plan = Plan()
    theme_dir = Path(opts.theme_dir)
    profile = Path(opts.profile_dir)
    chrome = profile / "chrome"

    # 1. Never mix two themes: keep the old chrome folder as a backup, or
    #    remove it when backups are turned off in Settings.
    if chrome.exists():
        if opts.backup_existing:
            stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
            plan.move(chrome, profile / f"chrome.backup-{stamp}")
            if opts.keep_backups > 0:
                old = list_backups(profile)
                for extra in old[: max(0, len(old) - (opts.keep_backups - 1))]:
                    plan.remove(extra)
        else:
            plan.remove(chrome)
    plan.mkdir(chrome)

    # 2. Theme files.
    for item in sorted(theme_dir.iterdir()):
        if item.name == "user.js" or is_junk(item):
            continue
        if item.is_dir():
            plan.copy_tree(item, chrome / item.name)
        elif item.is_file():
            plan.copy_file(item, chrome / item.name)

    # 3. user.js: back up the user's file once, then merge our prefs in.
    user_js = profile / "user.js"
    existing = user_js.read_text(encoding="utf-8", errors="replace") if user_js.is_file() else ""
    if user_js.is_file() and not (profile / USER_JS_BACKUP).exists() and BLOCK_START not in existing:
        plan.copy_file(user_js, profile / USER_JS_BACKUP)
    plan.write_text(user_js, merge_user_js(existing, collect_prefs(opts)))

    # 4. Remember which theme is installed.
    if opts.theme is not None:
        plan.write_text(chrome / SELECTED_THEME_FILE, json.dumps(opts.theme.to_dict(), indent=4))

    # 5. Custom script loader files go to the Firefox program folder.
    if opts.use_script_loader and opts.app_dir and opts.autoconfig_dir:
        for name, sub in APP_TARGETS.items():
            src = Path(opts.autoconfig_dir) / name
            if src.is_file():
                plan.copy_file(src, Path(opts.app_dir) / sub / name)
    return plan


def build_remove_plan(profile_dir: Path, app_dir: Path | None = None, remove_script_loader: bool = True) -> Plan:
    plan = Plan()
    profile = Path(profile_dir)
    chrome = profile / "chrome"
    if chrome.exists():
        plan.remove(chrome)

    # Take out only the block we added. Lines the user wrote (before or after
    # the install) stay. The old app deleted user.js entirely.
    user_js = profile / "user.js"
    if user_js.is_file():
        text = user_js.read_text(encoding="utf-8", errors="replace")
        if BLOCK_START in text:
            rest = strip_block(text)
            if rest.strip():
                plan.write_text(user_js, rest)
            else:
                plan.remove(user_js)
    if (profile / USER_JS_BACKUP).is_file():
        plan.remove(profile / USER_JS_BACKUP)

    if remove_script_loader and app_dir:
        for name, sub in APP_TARGETS.items():
            target = Path(app_dir) / sub / name
            if target.is_file():
                plan.remove(target)
    return plan


@dataclass(frozen=True)
class InstalledTheme:
    state: str  # "none" | "unknown" | "known"
    theme: Theme | None = None


def detect_installed_theme(profile_dir: Path | None) -> InstalledTheme:
    if not profile_dir:
        return InstalledTheme("none")
    chrome = Path(profile_dir) / "chrome"
    data_file = chrome / SELECTED_THEME_FILE
    if data_file.is_file():
        try:
            theme = Theme.from_dict(json.loads(data_file.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            theme = None
        if theme:
            return InstalledTheme("known", theme)
    if (chrome / "userChrome.css").is_file() or (chrome / "userContent.css").is_file():
        return InstalledTheme("unknown")
    return InstalledTheme("none")
