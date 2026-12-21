"""Export an installed theme to a zip file and import it again.

A package is a normal zip, so it can also be opened by hand:

    manifest.json   format name and version, app version, theme details
    chrome/...      the contents of <profile>/chrome
    user.js         only the prefs this app added for the theme

Import also accepts any zip that contains a userChrome.css or
userContent.css (for example a theme repository downloaded as a zip).
"""

from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .catalog import Theme
from .downloader import ThemeError, ThemeFiles, find_theme_files, is_junk, safe_extract, sanitize_name
from .installer import SELECTED_THEME_FILE
from .prefs import BLOCK_END, BLOCK_START, pref_lines

FORMAT = "firefox-theme-installer/theme"
FORMAT_VERSION = 1
MANIFEST = "manifest.json"


class ArchiveError(RuntimeError):
    pass


@dataclass(frozen=True)
class ExportResult:
    path: Path
    files: int
    theme: Theme


def _added_prefs(profile: Path) -> list[str]:
    """The prefs inside this app's block in user.js (not the user's own)."""
    user_js = profile / "user.js"
    if not user_js.is_file():
        return []
    text = user_js.read_text(encoding="utf-8", errors="replace")
    start, end = text.find(BLOCK_START), text.find(BLOCK_END)
    if start == -1 or end == -1:
        return []
    return pref_lines(text[start:end])


def installed_theme_meta(profile: Path) -> Theme:
    data_file = profile / "chrome" / SELECTED_THEME_FILE
    try:
        theme = Theme.from_dict(json.loads(data_file.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        theme = None
    return theme or Theme(title=f"{profile.name} theme", link="", description="Exported theme")


def default_export_name(theme: Theme, now: datetime | None = None) -> str:
    stamp = (now or datetime.now()).strftime("%Y-%m-%d")
    return f"{sanitize_name(theme.title)}-{stamp}.zip"


def export_theme(profile_dir: Path, dest: Path, app_version: str, now: datetime | None = None) -> ExportResult:
    profile = Path(profile_dir)
    chrome = profile / "chrome"
    if not chrome.is_dir() or not any(chrome.iterdir()):
        raise ArchiveError("This profile has no theme to export (its chrome folder is empty).")
    theme = installed_theme_meta(profile)
    manifest = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "app_version": app_version,
        "created": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
        "theme": theme.to_dict(),
    }
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    count = 0
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            zf.writestr(MANIFEST, json.dumps(manifest, indent=2, ensure_ascii=False))
            for path in sorted(chrome.rglob("*")):
                rel = path.relative_to(chrome)
                if any(is_junk(Path(part)) for part in rel.parts) or path.is_symlink():
                    continue
                if path.is_file():
                    zf.write(path, f"chrome/{rel.as_posix()}")
                    count += 1
            prefs = _added_prefs(profile)
            if prefs:
                zf.writestr("user.js", "\n".join(prefs) + "\n")
        tmp.replace(dest)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise ArchiveError(str(exc)) from exc
    return ExportResult(dest, count, theme)


def read_manifest(zip_path: Path) -> dict | None:
    try:
        with zipfile.ZipFile(zip_path) as zf:
            if MANIFEST not in zf.namelist():
                return None
            data = json.loads(zf.read(MANIFEST))
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise ArchiveError(f"Not a valid zip file: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return None
    if int(data.get("format_version", 0)) > FORMAT_VERSION:
        raise ArchiveError("This package was made by a newer version of the app.")
    return data


def import_theme(zip_path: Path, themes_dir: Path) -> tuple[Theme, ThemeFiles]:
    """Unpack a package (or any theme zip) into <cache>/themes/imported/<name>
    and return it ready to install, like a downloaded theme."""
    zip_path = Path(zip_path)
    if not zipfile.is_zipfile(zip_path):
        raise ArchiveError("Not a valid zip file.")
    manifest = read_manifest(zip_path)
    theme = Theme.from_dict(manifest.get("theme", {})) if manifest else None
    if theme is None:
        theme = Theme(title=zip_path.stem, link="", description="Imported theme")

    imported = Path(themes_dir) / "imported"
    imported.mkdir(parents=True, exist_ok=True)
    folder = imported / sanitize_name(theme.title)
    tmp = Path(tempfile.mkdtemp(prefix="import-", dir=imported))
    try:
        try:
            safe_extract(zip_path, tmp)
        except (zipfile.BadZipFile, ThemeError) as exc:
            raise ArchiveError(str(exc)) from exc
        (tmp / MANIFEST).unlink(missing_ok=True)
        if folder.exists():
            shutil.rmtree(folder)
        shutil.move(str(tmp), str(folder))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    files = find_theme_files(folder)
    if files is None:
        shutil.rmtree(folder, ignore_errors=True)
        raise ArchiveError("No userChrome.css or userContent.css found in this file.")
    if files.user_js is None and (folder / "user.js").is_file():
        files = ThemeFiles(files.kind, files.chrome_dir, folder / "user.js")
    return theme, files
