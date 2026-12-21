import json

import pytest

from firefox_theme_installer.core.catalog import (
    STORE_SITE,
    Theme,
    ThemeCatalog,
    custom_theme,
    is_supported_repo_url,
    normalize_repo_url,
    repo_name,
)
from firefox_theme_installer.core.net import DownloadError

NEW_FORMAT = [
    {"title": "RealFire", "slug": "realfire", "description": "A red theme",
     "repository": "https://github.com/Hakanbaban53/RealFire",
     "screenshots": [{"src": "/assets/img/themes/realfire.webp", "alt": "x"}],
     "tags": ["dark", "minimal"]},
    {"title": "Blue", "description": "Blue things", "repository": "https://gitlab.com/a/blue",
     "screenshots": [], "tags": ["light"]},
]
OLD_FORMAT = [
    {"title": "Old", "link": "https://github.com/x/old", "description": "d",
     "image": "images/themes/old.webp", "tags": ["dark"]},
    {"title": "Broken"},  # no link
    "not a dict",
]


def test_new_store_format():
    cat = ThemeCatalog.from_json(NEW_FORMAT)
    t = cat.get("RealFire")
    assert t.link == "https://github.com/Hakanbaban53/RealFire"
    assert t.image == STORE_SITE + "/assets/img/themes/realfire.webp"
    assert cat.get("Blue").image is None


def test_old_format_and_bad_entries_skipped():
    cat = ThemeCatalog.from_json(OLD_FORMAT)
    assert [t.title for t in cat.themes] == ["Old"]
    assert cat.themes[0].image.endswith("/docs/images/themes/old.webp")


def test_non_list_raises():
    with pytest.raises(ValueError):
        ThemeCatalog.from_json("nope")


def test_filter_sort_paginate():
    themes = [Theme(f"T{i:02d}", f"https://github.com/a/t{i}", tags=["dark" if i % 2 else "light"])
              for i in range(40)]
    cat = ThemeCatalog(themes)
    assert len(cat.filter("t0")) == 10
    assert all("dark" in t.tags for t in cat.filter(tag="dark"))
    assert cat.all_tags() == ["dark", "light"]
    desc = cat.sort(cat.themes, "title", descending=True)
    assert desc[0].title == "T39"
    items, pages, page = cat.paginate(desc, 3, per_page=15)
    assert pages == 3 and page == 3 and len(items) == 10
    _, pages, page = cat.paginate([], 5)
    assert pages == 1 and page == 1


def test_search_matches_description():
    cat = ThemeCatalog.from_json(NEW_FORMAT)
    assert [t.title for t in cat.filter("blue things")] == ["Blue"]


def test_load_uses_fresh_cache(tmp_path):
    cache = tmp_path / "themes.json"
    cache.write_text(json.dumps(NEW_FORMAT))
    def fetch(url):
        raise AssertionError("should not download")
    assert len(ThemeCatalog.load(cache, fetch=fetch).themes) == 2


def test_load_downloads_and_falls_back(tmp_path):
    cache = tmp_path / "d" / "themes.json"
    calls = []
    def fetch(url):
        calls.append(url)
        if url == "first":
            raise DownloadError("404")
        return json.dumps(NEW_FORMAT).encode()
    cat = ThemeCatalog.load(cache, urls=["first", "second"], fetch=fetch)
    assert calls == ["first", "second"] and len(cat.themes) == 2
    assert cache.is_file()


def test_load_uses_stale_cache_when_offline(tmp_path):
    cache = tmp_path / "themes.json"
    cache.write_text(json.dumps(NEW_FORMAT))
    def fetch(url):
        raise DownloadError("offline")
    cat = ThemeCatalog.load(cache, urls=["x"], fetch=fetch, force=True)
    assert len(cat.themes) == 2


def test_load_fails_cleanly(tmp_path):
    def fetch(url):
        raise DownloadError("offline")
    with pytest.raises(DownloadError):
        ThemeCatalog.load(tmp_path / "none.json", urls=["x"], fetch=fetch)


@pytest.mark.parametrize("url,ok", [
    ("https://github.com/Hakanbaban53/RealFire", True),
    ("github.com/a/b", True),
    ("https://gitlab.com/group/sub/repo", True),
    ("https://codeberg.org/a/b", True),
    ("https://git.gay/a/b", True),
    ("https://github.com/onlyowner", False),
    ("https://evil.com/github.com/a/b", False),  # old check was a substring test
    ("https://github.com.evil.io/a/b", False),
    ("ftp://github.com/a/b", False),
])
def test_supported_urls(url, ok):
    assert is_supported_repo_url(url) is ok


def test_normalize_and_name():
    assert normalize_repo_url("https://github.com/a/b.git/") == "https://github.com/a/b"
    assert normalize_repo_url("https://github.com/a/b/tree/main/chrome") == "https://github.com/a/b"
    assert normalize_repo_url("https://gitlab.com/g/s/r/-/tree/main") == "https://gitlab.com/g/s/r"
    assert repo_name("https://github.com/Hakanbaban53/RealFire/") == "RealFire"
    t = custom_theme("github.com/a/Cool.git")
    assert t.title == "Cool" and t.link == "https://github.com/a/Cool" and t.tags == ["custom"]


def test_tag_filter_ignores_case():
    cat = ThemeCatalog([Theme("A", "https://github.com/a/a", tags=["Dark"])])
    assert len(cat.filter(tag="dark")) == 1


def test_empty_cached_list_is_refreshed(tmp_path):
    cache = tmp_path / "themes.json"
    cache.write_text("[]")
    fresh = [{"title": "A", "repository": "https://github.com/a/a"}]
    cat = ThemeCatalog.load(cache, urls=["u"], fetch=lambda url: json.dumps(fresh).encode())
    assert len(cat.themes) == 1


STORE_ENTRIES = [
    {"title": "Newest", "slug": "newest", "repository": "https://github.com/alice/newest", "homepage": None,
     "screenshots": [{"src": "/assets/img/themes/newest-1.png"}, {"src": "/assets/img/themes/newest-2.png"}],
     "tags": ["dark"], "stats": {"stars": 3, "updatedAt": "2026-12-01T10:00:00Z", "accessible": True}},
    {"title": "alpha", "slug": "alpha", "repository": "https://github.com/bob/alpha", "homepage": "https://bob.dev",
     "screenshots": [], "tags": [], "stats": {"stars": 120, "updatedAt": "2025-01-01T00:00:00Z", "accessible": False}},
    {"title": "Zeta", "repository": "https://github.com/carol/zeta", "stats": {"updatedAt": "2026-12-19T18:35:29Z"}},
    {"title": "Old format", "link": "https://github.com/dan/old", "image": "assets/img/old.png"},
]


def test_store_metadata_is_read():
    catalog = ThemeCatalog.from_json(STORE_ENTRIES)
    newest = catalog.get("Newest")
    assert newest.stars == 3 and newest.accessible is True and newest.position == 0
    assert newest.updated_date.year == 2026
    assert newest.images == [
        "https://firefoxcss-store.github.io/assets/img/themes/newest-1.png",
        "https://firefoxcss-store.github.io/assets/img/themes/newest-2.png",
    ]
    assert newest.image == newest.images[0]
    assert newest.author == "alice" and newest.author_url == "https://github.com/alice"
    assert newest.store_page == "https://firefoxcss-store.github.io/themes/newest/"
    alpha = catalog.get("alpha")
    assert alpha.homepage == "https://bob.dev" and alpha.accessible is False
    old = catalog.get("Old format")
    assert old.stars is None and old.updated is None and old.store_page is None and old.images


def test_sort_orders_match_the_store():
    catalog = ThemeCatalog.from_json(STORE_ENTRIES)
    titles = lambda ts: [t.title for t in ts]  # noqa: E731
    assert titles(catalog.sort(catalog.themes, "store")) == ["Newest", "alpha", "Zeta", "Old format"]
    assert titles(catalog.sort(catalog.themes, "updated")) == ["Zeta", "Newest", "alpha", "Old format"]
    assert titles(catalog.sort(catalog.themes, "stars")) == ["alpha", "Newest", "Zeta", "Old format"]
    assert titles(catalog.sort(catalog.themes, "title")) == ["alpha", "Newest", "Old format", "Zeta"]
    # flipped: unknown values still last
    assert titles(catalog.sort(catalog.themes, "stars", descending=True))[-2:] == ["Zeta", "Old format"]


def test_theme_survives_its_own_round_trip():
    theme = ThemeCatalog.from_json(STORE_ENTRIES).get("Newest")
    again = Theme.from_dict(theme.to_dict())
    assert (again.stars, again.updated, again.images, again.slug) == (theme.stars, theme.updated, theme.images, theme.slug)


def test_bad_slug_gets_no_store_link():
    theme = Theme.from_dict({"title": "x", "repository": "https://github.com/a/x", "slug": "../../evil"})
    assert theme.store_page is None


def test_newer_version_in_the_store():
    from datetime import datetime, timezone

    from firefox_theme_installer.core.catalog import Theme, ThemeCatalog

    store = ThemeCatalog([
        Theme("ShyFox", "https://github.com/Naezr/ShyFox", slug="shyfox", updated="2026-12-10T00:00:00Z"),
        Theme("Other", "https://github.com/a/other", updated="2026-12-01T00:00:00Z"),
    ])
    # downloaded when the store said Dec 1: a newer push since
    old = Theme("ShyFox", "https://github.com/Naezr/ShyFox", slug="shyfox", updated="2026-12-01T00:00:00Z")
    assert store.newer_version(old).title == "ShyFox"
    same = Theme("ShyFox", "https://github.com/Naezr/ShyFox", slug="shyfox", updated="2026-12-10T00:00:00Z")
    assert store.newer_version(same) is None
    # installed by an older app version (no date kept): compare with the install time
    bare = Theme("Renamed", "https://github.com/Naezr/ShyFox.git/")
    assert store.newer_version(bare, datetime(2026, 12, 5, tzinfo=timezone.utc)).slug == "shyfox"
    assert store.newer_version(bare, datetime(2026, 12, 20, tzinfo=timezone.utc)) is None
    assert store.newer_version(bare) is None
    assert store.newer_version(Theme("Mine", "https://github.com/me/mine"), datetime(2020, 1, 1)) is None
