"""New-version check."""

import json

import pytest

from firefox_theme_installer.core.net import DownloadError
from firefox_theme_installer.core.updates import check_for_update, parse_version


def test_parse_version():
    assert parse_version("VL3.1.0") == (3, 1, 0)
    assert parse_version("v3.1") == (3, 1, 0)
    with pytest.raises(ValueError):
        parse_version("nightly")


def test_check_for_update():
    data = {"tag_name": "V3.2.0", "html_url": "https://github.com/Hakanbaban53/Firefox-Theme-Installer/releases/tag/V3.2.0"}
    info = check_for_update("3.1.0", fetch=lambda url: json.dumps(data).encode())
    assert info.newer and info.latest == "V3.2.0" and info.url.endswith("V3.2.0")
    same = check_for_update("3.2.0", fetch=lambda url: json.dumps(data).encode())
    assert not same.newer
    odd = check_for_update("3.1.0", fetch=lambda url: json.dumps({"tag_name": "V9", "html_url": "https://evil.example/x"}).encode())
    assert odd.url == "https://github.com/Hakanbaban53/Firefox-Theme-Installer/releases"
    def offline(url):
        raise DownloadError("offline")
    with pytest.raises(DownloadError):
        check_for_update("3.1.0", fetch=offline)
