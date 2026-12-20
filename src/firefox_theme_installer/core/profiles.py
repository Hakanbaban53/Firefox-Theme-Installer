"""Reading Firefox's profiles.ini to find the profile Firefox opens by default."""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path

from .platform import PlatformInfo


@dataclass(frozen=True)
class Profile:
    name: str
    path: Path
    is_default: bool = False


def _parser(ini: Path) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str  # keep key case (Default, IsRelative, Path)
    parser.read(ini, encoding="utf-8")
    return parser


def _resolve(firefox_dir: Path, raw: str, relative: bool) -> Path:
    raw = raw.replace("\\", "/") if relative else raw
    return (firefox_dir / raw) if relative else Path(raw)


def read_profiles(firefox_dir: Path) -> list[Profile]:
    """All [ProfileN] entries in profiles.ini, marking the default one."""
    firefox_dir = Path(firefox_dir)
    ini = firefox_dir / "profiles.ini"
    if not ini.is_file():
        return []
    parser = _parser(ini)
    default = default_profile(firefox_dir, parser)
    profiles = []
    for section in parser.sections():
        if not section.startswith("Profile") or "Path" not in parser[section]:
            continue
        sec = parser[section]
        path = _resolve(firefox_dir, sec["Path"], sec.get("IsRelative", "1") == "1")
        profiles.append(
            Profile(sec.get("Name", path.name), path, default is not None and path == default)
        )
    return profiles


def default_profile(firefox_dir: Path, parser: configparser.ConfigParser | None = None) -> Path | None:
    """The profile Firefox uses when started normally.

    Order: the [Install...] section's Default (what modern Firefox uses),
    then the [ProfileN] marked Default=1, then the only/first profile.
    """
    firefox_dir = Path(firefox_dir)
    ini = firefox_dir / "profiles.ini"
    if parser is None:
        if not ini.is_file():
            return None
        parser = _parser(ini)

    for section in parser.sections():
        if section.startswith("Install") and parser[section].get("Default"):
            # Install sections always hold a path relative to the Firefox dir
            # unless it's absolute.
            raw = parser[section]["Default"]
            p = Path(raw)
            return p if p.is_absolute() else firefox_dir / raw.replace("\\", "/")

    first = None
    for section in parser.sections():
        sec = parser[section]
        if not section.startswith("Profile") or "Path" not in sec:
            continue
        path = _resolve(firefox_dir, sec["Path"], sec.get("IsRelative", "1") == "1")
        if sec.get("Default") == "1":
            return path
        first = first or path
    return first


def all_profiles(info: PlatformInfo) -> list[Profile]:
    """Every profile from every Firefox data folder (release, snap, flatpak...)."""
    found, seen = [], set()
    for data_dir in info.firefox_data_dirs:
        for prof in read_profiles(data_dir):
            if prof.path not in seen:
                seen.add(prof.path)
                found.append(prof)
    return found


def find_default_profile(info: PlatformInfo) -> Path | None:
    """Default profile from the first Firefox data dir that has one."""
    for data_dir in info.firefox_data_dirs:
        profile = default_profile(data_dir)
        if profile is not None:
            return profile
    return None
