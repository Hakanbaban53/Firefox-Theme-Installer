"""Download cache size and cleanup."""



def test_clear_downloads_keeps_settings_and_theme_list(tmp_path):
    from firefox_theme_installer.core.cache import clear_downloads, downloads_size, human_size
    from firefox_theme_installer.core.platform import get_platform

    info = get_platform("linux", env={"XDG_CACHE_HOME": str(tmp_path)}, home=tmp_path)
    (info.themes_dir / "a").mkdir(parents=True)
    (info.themes_dir / "a" / "userChrome.css").write_bytes(b"x" * 2048)
    info.image_cache_dir.mkdir(parents=True)
    (info.image_cache_dir / "shot.png").write_bytes(b"y" * 1024)
    info.settings_file.write_text("{}")
    info.catalog_file.parent.mkdir(parents=True, exist_ok=True)
    info.catalog_file.write_text("[]")
    assert downloads_size(info) == 3072
    assert clear_downloads(info) == 3072
    assert downloads_size(info) == 0
    assert info.settings_file.exists() and info.catalog_file.exists()
    assert human_size(0) == "0 B" and human_size(3072) == "3.0 KB" and human_size(5 * 1024**3) == "5.0 GB"


def test_old_unpacked_versions_are_removed(tmp_path):
    from firefox_theme_installer.core.cache import remove_old_runtimes

    for name in ("app-2.9.0", "app-3.0.0", "themes", "app-old-file"):
        (tmp_path / name).mkdir() if name != "app-old-file" else (tmp_path / name).write_text("x")
    removed = remove_old_runtimes(tmp_path / "app-3.0.0")
    assert removed == [tmp_path / "app-2.9.0"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["app-3.0.0", "app-old-file", "themes"]
    # never anything outside the app-<version> pattern
    assert remove_old_runtimes(tmp_path / "themes") == []
