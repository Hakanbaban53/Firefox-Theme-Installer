"""Download a theme repository as a zip and find its userChrome.css folder."""

from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

from .catalog import Theme, normalize_repo_url
from .net import DownloadError, ProgressCallback, download_to

THEME_FILES = ("userChrome.css", "userContent.css")
# Repository folders and files that never belong in <profile>/chrome.
SKIP_DIRS = {".git", ".github", ".gitlab", ".vscode", ".idea", "__MACOSX", "node_modules"}
SKIP_FILES = {".DS_Store", "Thumbs.db", "desktop.ini", ".gitignore", ".gitattributes", ".gitmodules",
              ".fti-keep", ".fti-prefs.js"}  # the last two are this app's own notes in chrome folders


def is_junk(path: Path) -> bool:
    return path.name in SKIP_DIRS or path.name in SKIP_FILES


class ThemeError(RuntimeError):
    pass


@dataclass(frozen=True)
class ThemeFiles:
    kind: str          # "userChrome.css" or "userContent.css"
    chrome_dir: Path   # folder whose contents go into <profile>/chrome
    user_js: Path | None = None  # user.js shipped with the theme, if any


def sanitize_name(title: str) -> str:
    bad = '<>:"/\\|?*'
    cleaned = "".join("_" if c in bad or ord(c) < 32 else c for c in title).strip(" .")
    return cleaned or "theme"


def archive_urls(repo_url: str) -> list[str]:
    """Zip URLs to try, default branch first. The old code assumed GitHub
    repos use `master` and every other host `main`, which broke many themes."""
    base = normalize_repo_url(repo_url)
    host = urlparse(base).hostname
    name = base.rstrip("/").rsplit("/", 1)[-1]
    if host == "github.com":
        return [
            f"{base}/archive/HEAD.zip",
            f"{base}/archive/refs/heads/main.zip",
            f"{base}/archive/refs/heads/master.zip",
        ]
    if host in ("gitlab.com", "git.gay"):
        return [f"{base}/-/archive/{b}/{name}-{b}.zip" for b in ("HEAD", "main", "master")]
    if host == "codeberg.org":
        return [f"{base}/archive/{b}.zip" for b in ("HEAD", "main", "master")]
    raise ThemeError(f"Unsupported repository host: {host}")


MAX_ENTRIES = 20_000
MAX_UNPACKED = 500 * 1024 * 1024  # 500 MB


def safe_extract(zip_path: Path, target: Path, max_entries: int = MAX_ENTRIES,
                 max_bytes: int = MAX_UNPACKED) -> None:
    """Extract a zip, refusing entries that would land outside `target`,
    skipping symlinks, and refusing archives that unpack to absurd sizes."""
    target = Path(target).resolve()
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        infos = zf.infolist()
        if len(infos) > max_entries or sum(i.file_size for i in infos) > max_bytes:
            raise ThemeError("The archive is too large to be a Firefox theme.")
        for info in infos:
            name = PurePosixPath(info.filename.replace("\\", "/"))
            if name.is_absolute() or ".." in name.parts:
                raise ThemeError(f"Unsafe path in archive: {info.filename}")
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:  # symlink
                continue
            dest = (target / name).resolve()
            if not dest.is_relative_to(target):
                raise ThemeError(f"Unsafe path in archive: {info.filename}")
            if info.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)


def find_theme_files(folder: Path) -> ThemeFiles | None:
    """Shallowest folder holding userChrome.css (preferred) or userContent.css."""
    folder = Path(folder)
    best: tuple[int, int, int, Path, str] | None = None
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        depth = len(Path(root).relative_to(folder).parts)
        not_chrome = 0 if Path(root).name.lower() == "chrome" else 1
        for rank, name in enumerate(THEME_FILES):
            if name in files:
                # userChrome.css first, then the shallowest folder, then one
                # actually called "chrome"
                cand = (rank, depth, not_chrome, Path(root), name)
                if best is None or cand[:3] < best[:3]:
                    best = cand
                break
    if best is None:
        return None
    chrome_dir = best[3]
    user_js = None
    for candidate in (chrome_dir / "user.js", chrome_dir.parent / "user.js"):
        if candidate.is_file() and candidate.resolve().is_relative_to(folder.resolve()):
            user_js = candidate
            break
    return ThemeFiles(kind=best[4], chrome_dir=chrome_dir, user_js=user_js)


class ThemeDownloader:
    def __init__(self, theme: Theme, themes_dir: Path, download=download_to):
        self.theme = theme
        self.themes_dir = Path(themes_dir)
        self.name = sanitize_name(theme.title)
        self.zip_path = self.themes_dir / f"{self.name}.zip"
        self.folder = self.themes_dir / self.name
        self._download = download

    def _zip_ok(self) -> bool:
        if not self.zip_path.is_file():
            return False
        try:
            with zipfile.ZipFile(self.zip_path) as zf:
                return zf.testzip() is None
        except zipfile.BadZipFile:
            return False

    def download(self, force: bool = False, progress: ProgressCallback | None = None) -> None:
        if self._zip_ok() and not force:
            return
        errors = []
        for url in archive_urls(self.theme.link):
            try:
                self._download(url, self.zip_path, progress)
            except DownloadError as exc:
                errors.append(str(exc))
                continue
            if self._zip_ok():
                return
            errors.append(f"{url}: not a valid zip")
        self.zip_path.unlink(missing_ok=True)
        raise ThemeError("Could not download the theme. " + " | ".join(errors))

    def extract(self, force: bool = False) -> None:
        if self.folder.is_dir() and not force:
            return
        self.themes_dir.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="extract-", dir=self.themes_dir))
        try:
            safe_extract(self.zip_path, tmp)
            entries = [p for p in tmp.iterdir() if p.name not in SKIP_DIRS]
            root = entries[0] if len(entries) == 1 and entries[0].is_dir() else tmp
            if self.folder.exists():
                shutil.rmtree(self.folder)
            shutil.move(str(root), str(self.folder))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def process(self, clean: bool = False, progress: ProgressCallback | None = None) -> ThemeFiles:
        """Download (unless cached), extract and locate the theme files.
        `clean` forces a fresh download and extraction."""
        self.download(force=clean, progress=progress)
        try:
            self.extract(force=clean)
        except (zipfile.BadZipFile, ThemeError):
            # A cached zip may be from an older download; retry once fresh.
            self.download(force=True, progress=progress)
            self.extract(force=True)
        files = find_theme_files(self.folder)
        if files is None:
            raise ThemeError("No userChrome.css or userContent.css found in the theme.")
        return files
