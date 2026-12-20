"""fx-autoconfig manifest cache and file copies."""

import json

from firefox_theme_installer.core import autoconfig
from firefox_theme_installer.core.net import DownloadError


def test_manifest_is_not_downloaded_every_time(tmp_path):
    calls = []
    def fetch(url):
        calls.append(url)
        return json.dumps({"fx-autoconfig": {"config.js": "https://x/config.js"}}).encode()
    assert autoconfig.load_manifest(tmp_path, fetch=fetch) == {"config.js": "https://x/config.js"}
    autoconfig.load_manifest(tmp_path, fetch=fetch)
    assert len(calls) == 1


def test_manifest_falls_back_to_bundled_copy(tmp_path):
    def fetch(url):
        raise DownloadError("offline")
    manifest = autoconfig.load_manifest(tmp_path, fetch=fetch)
    assert "config.js" in manifest and "user.js" in manifest


def test_ensure_files_reports_failures(tmp_path):
    def download(url, dest, progress=None):
        if "bad" in url:
            raise DownloadError("404")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("ok")
    failed = autoconfig.ensure_files(tmp_path, {"a.js": "https://good/a", "b.js": "https://bad/b"}, download)
    assert failed == ["b.js"] and (tmp_path / "a.js").is_file()
