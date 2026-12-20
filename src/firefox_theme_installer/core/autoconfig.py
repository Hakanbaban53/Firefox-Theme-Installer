"""fx-autoconfig ("Custom Script Loader") support files."""

from __future__ import annotations

import json
from pathlib import Path

from .. import DATA_DIR
from .net import DownloadError, ProgressCallback, download_to, fetch_bytes, is_older_than

MANIFEST_URL = (
    "https://raw.githubusercontent.com/Hakanbaban53/RealFire-Installer/"
    "main/src/data/online/fx-autoconfig.json"
)
BUNDLED_MANIFEST = DATA_DIR / "fx-autoconfig.json"

# Where each file goes, relative to the Firefox application folder.
APP_TARGETS = {
    "config.js": ".",
    "mozilla.cfg": ".",
    "config-prefs.js": "defaults/pref",
    "local-settings.js": "defaults/pref",
}
PROFILE_FILE = "user.js"


MANIFEST_MAX_AGE = 3 * 24 * 3600


def load_manifest(cache_dir: Path, fetch=fetch_bytes, max_age: float = MANIFEST_MAX_AGE) -> dict[str, str]:
    """{file name: url}. Uses the cached online manifest while it's fresh,
    refreshes it otherwise, and falls back to the copy bundled with the app.
    (It used to be downloaded on every theme download.)"""
    cache_file = Path(cache_dir) / "data" / "fx-autoconfig.json"
    sources = []
    if is_older_than(cache_file, max_age):
        try:
            raw = fetch(MANIFEST_URL)
            data = json.loads(raw)
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_bytes(raw)
            sources.append(data)
        except (DownloadError, ValueError):
            pass
    for path in (cache_file, BUNDLED_MANIFEST):
        try:
            sources.append(json.loads(Path(path).read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    for data in sources:
        files = data.get("fx-autoconfig") if isinstance(data, dict) else None
        if isinstance(files, dict) and files:
            return {str(k): str(v) for k, v in files.items()}
    return {}


def missing_files(manifest: dict[str, str], autoconfig_dir: Path) -> dict[str, str]:
    return {name: url for name, url in manifest.items() if not (Path(autoconfig_dir) / name).is_file()}


def ensure_files(
    autoconfig_dir: Path,
    manifest: dict[str, str],
    download=download_to,
    progress: ProgressCallback | None = None,
) -> list[str]:
    """Download missing files. Returns the names that could not be fetched."""
    failed = []
    for name, url in missing_files(manifest, autoconfig_dir).items():
        try:
            download(url, Path(autoconfig_dir) / name, progress)
        except DownloadError:
            failed.append(name)
    return failed
