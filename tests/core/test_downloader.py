import io
import zipfile

import pytest

from firefox_theme_installer.core.catalog import Theme
from firefox_theme_installer.core.downloader import (
    ThemeDownloader,
    ThemeError,
    archive_urls,
    find_theme_files,
    safe_extract,
    sanitize_name,
)
from firefox_theme_installer.core.net import DownloadError


def make_zip(entries: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_archive_urls_try_default_branch_first():
    urls = archive_urls("https://github.com/a/b/")
    assert urls[0] == "https://github.com/a/b/archive/HEAD.zip"
    assert "https://github.com/a/b/archive/refs/heads/master.zip" in urls
    gl = archive_urls("https://gitlab.com/g/r")
    assert gl[1] == "https://gitlab.com/g/r/-/archive/main/r-main.zip"
    assert archive_urls("https://codeberg.org/a/b")[1] == "https://codeberg.org/a/b/archive/main.zip"
    with pytest.raises(ThemeError):
        archive_urls("https://example.com/a/b")


def test_sanitize_name():
    assert sanitize_name('a/b\\c:d*?"<>|') == "a_b_c_d______"
    assert sanitize_name("...") == "theme"


def test_safe_extract_blocks_traversal(tmp_path):
    z = tmp_path / "bad.zip"
    z.write_bytes(make_zip({"../evil.txt": "x"}))
    with pytest.raises(ThemeError):
        safe_extract(z, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()


def test_find_theme_files_prefers_shallow_userchrome(tmp_path):
    (tmp_path / "chrome" / "deep").mkdir(parents=True)
    (tmp_path / "chrome" / "userChrome.css").write_text("")
    (tmp_path / "chrome" / "deep" / "userChrome.css").write_text("")
    (tmp_path / "user.js").write_text('user_pref("a", 1);')
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "userChrome.css").write_text("")
    files = find_theme_files(tmp_path)
    assert files.kind == "userChrome.css"
    assert files.chrome_dir == tmp_path / "chrome"
    assert files.user_js == tmp_path / "user.js"


def test_find_theme_files_content_only(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "userContent.css").write_text("")
    assert find_theme_files(tmp_path).kind == "userContent.css"
    assert find_theme_files(tmp_path / "x").chrome_dir == tmp_path / "x"


def test_find_theme_files_none(tmp_path):
    assert find_theme_files(tmp_path) is None


def fake_download(zip_bytes, fail_first=0):
    calls = []
    def download(url, dest, progress=None):
        calls.append(url)
        if len(calls) <= fail_first:
            raise DownloadError("404")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(zip_bytes)
    download.calls = calls
    return download


THEME_ZIP = make_zip({
    "RealFire-main/README.md": "hi",
    "RealFire-main/user.js": 'user_pref("browser.compactmode.show", true);',
    "RealFire-main/chrome/userChrome.css": "/* css */",
    "RealFire-main/chrome/icons/a.svg": "<svg/>",
})


def test_process_downloads_extracts_and_finds(tmp_path):
    dl = fake_download(THEME_ZIP, fail_first=1)
    theme = Theme("Real/Fire", "https://github.com/Hakanbaban53/RealFire")
    d = ThemeDownloader(theme, tmp_path / "themes", download=dl)
    files = d.process()
    assert len(dl.calls) == 2  # HEAD failed, main worked
    assert d.folder == tmp_path / "themes" / "Real_Fire"
    assert files.chrome_dir == d.folder / "chrome"
    assert (files.chrome_dir / "icons" / "a.svg").is_file()
    assert files.user_js == d.folder / "user.js"
    # second run uses the cache
    d.process()
    assert len(dl.calls) == 2
    # clean install downloads again
    d.process(clean=True)
    assert len(dl.calls) == 3


def test_process_no_theme_files(tmp_path):
    dl = fake_download(make_zip({"x-main/README.md": "hi"}))
    d = ThemeDownloader(Theme("x", "https://github.com/a/x"), tmp_path, download=dl)
    with pytest.raises(ThemeError):
        d.process()


def test_process_all_urls_fail(tmp_path):
    def download(url, dest, progress=None):
        raise DownloadError("offline")
    d = ThemeDownloader(Theme("x", "https://github.com/a/x"), tmp_path, download=download)
    with pytest.raises(ThemeError):
        d.process()
    assert not d.zip_path.exists()


def test_html_error_page_is_not_a_zip(tmp_path):
    dl = fake_download(b"<html>not found</html>")
    d = ThemeDownloader(Theme("x", "https://github.com/a/x"), tmp_path, download=dl)
    with pytest.raises(ThemeError):
        d.process()


def test_theme_detection_prefers_folder_named_chrome(tmp_path):
    for name in ("alpha", "chrome"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "userChrome.css").write_text("")
    assert find_theme_files(tmp_path).chrome_dir == tmp_path / "chrome"


def test_extract_size_limit(tmp_path):
    z = tmp_path / "big.zip"
    with zipfile.ZipFile(z, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("a.css", "0" * 5000)
    with pytest.raises(ThemeError):
        safe_extract(z, tmp_path / "out", max_bytes=1000)
