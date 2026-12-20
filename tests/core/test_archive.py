"""Theme export and import (zip)."""

import json
import zipfile
from datetime import datetime

import pytest

from firefox_theme_installer.core.archive import (
    FORMAT,
    ArchiveError,
    default_export_name,
    export_theme,
    import_theme,
    read_manifest,
)
from firefox_theme_installer.core.catalog import Theme
from firefox_theme_installer.core.fileops import Executor
from firefox_theme_installer.core.installer import InstallOptions, build_install_plan, detect_installed_theme
from helpers import installed_profile


def test_export_then_import_round_trip(tmp_path):
    profile = installed_profile(tmp_path)
    out = tmp_path / "out" / "RealFire.zip"
    result = export_theme(profile, out, "3.1.0", now=datetime(2026, 12, 20))
    assert result.path == out and result.files == 3 and result.theme.title == "RealFire"
    with zipfile.ZipFile(out) as zf:
        names = set(zf.namelist())
        manifest = json.loads(zf.read("manifest.json"))
        user_js = zf.read("user.js").decode()
    assert {"chrome/userChrome.css", "chrome/icons/a.svg"} <= names
    assert "chrome/.DS_Store" not in names
    assert manifest["format"] == FORMAT and manifest["app_version"] == "3.1.0"
    assert "legacyUserProfileCustomizations" in user_js and "mine" not in user_js  # only our prefs

    theme, files = import_theme(out, tmp_path / "themes")
    assert theme.title == "RealFire" and theme.link == "https://github.com/a/RealFire"
    assert files.chrome_dir == tmp_path / "themes" / "imported" / "RealFire" / "chrome"
    assert (files.chrome_dir / "icons" / "a.svg").is_file()
    assert files.user_js is not None

    # and it installs into a new profile like a downloaded theme
    new_profile = tmp_path / "new"
    new_profile.mkdir()
    opts = InstallOptions(files.chrome_dir, new_profile, theme=theme, theme_user_js=files.user_js)
    assert Executor("linux").run(build_install_plan(opts)).ok
    assert detect_installed_theme(new_profile).theme.title == "RealFire"
    assert "legacyUserProfileCustomizations" in (new_profile / "user.js").read_text()


def test_export_needs_a_theme(tmp_path):
    (tmp_path / "chrome").mkdir()
    with pytest.raises(ArchiveError):
        export_theme(tmp_path, tmp_path / "x.zip", "3.1.0")


def test_import_plain_theme_zip(tmp_path):
    z = tmp_path / "Cool-Theme.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("Cool-main/chrome/userChrome.css", "x")
        zf.writestr("Cool-main/README.md", "hi")
    theme, files = import_theme(z, tmp_path / "themes")
    assert theme.title == "Cool-Theme" and files.kind == "userChrome.css"
    assert files.chrome_dir.name == "chrome"


def test_import_rejects_bad_files(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_text("not a zip")
    with pytest.raises(ArchiveError):
        import_theme(bad, tmp_path / "themes")
    empty = tmp_path / "empty.zip"
    with zipfile.ZipFile(empty, "w") as zf:
        zf.writestr("readme.txt", "no theme here")
    with pytest.raises(ArchiveError):
        import_theme(empty, tmp_path / "themes")
    assert not (tmp_path / "themes" / "imported" / "empty").exists()
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../../escape.css", "x")
    with pytest.raises(ArchiveError):
        import_theme(evil, tmp_path / "themes")


def test_newer_package_format_is_refused(tmp_path):
    z = tmp_path / "future.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"format": FORMAT, "format_version": 99}))
    with pytest.raises(ArchiveError):
        read_manifest(z)


def test_default_export_name():
    assert default_export_name(Theme("Real/Fire", ""), datetime(2026, 12, 20)) == "Real_Fire-2026-12-20.zip"
