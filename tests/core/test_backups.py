"""Backups of the chrome folder: list, restore, back up now, delete, pin."""
import json
from datetime import datetime

import pytest

from firefox_theme_installer.core.backups import (
    PIN_FILE,
    PREFS_FILE,
    backup_folders,
    build_backup_plan,
    build_delete_plan,
    build_restore_plan,
    list_backups,
    new_backup_path,
    set_pinned,
)
from firefox_theme_installer.core.catalog import Theme
from firefox_theme_installer.core.fileops import Executor
from firefox_theme_installer.core.installer import InstallOptions, build_install_plan, build_remove_plan
from firefox_theme_installer.core.prefs import BLOCK_START


def chrome_with(folder, css, theme=None):
    folder.mkdir(parents=True)
    (folder / "userChrome.css").write_text(css)
    if theme:
        (folder / "selected_theme_data.json").write_text(json.dumps(Theme(theme, "https://github.com/a/b").to_dict()))
    return folder


def run(plan):
    result = Executor("linux").run(plan)
    assert result.ok, result.errors


def test_list_reads_date_theme_and_pin(tmp_path):
    chrome_with(tmp_path / "chrome.backup-20261201-100000", "a", "Old Theme")
    chrome_with(tmp_path / "chrome.backup-20261220-090000", "b")
    (tmp_path / "chrome.backup-oops").mkdir()  # unknown name: listed, no date
    (tmp_path / "chrome").mkdir()
    set_pinned(tmp_path / "chrome.backup-20261201-100000", True)
    found = list_backups(tmp_path)
    assert [b.name for b in found] == ["chrome.backup-oops", "chrome.backup-20261220-090000",
                                       "chrome.backup-20261201-100000"]
    newest = found[1]
    assert newest.created == datetime(2026, 12, 20, 9, 0) and newest.theme is None and newest.has_css
    old = found[2]
    assert old.theme.title == "Old Theme" and old.pinned
    assert found[0].created is None and not found[0].has_css
    set_pinned(old.path, False)
    assert not list_backups(tmp_path)[2].pinned
    assert list_backups(tmp_path / "missing") == []


def test_new_names_never_collide(tmp_path):
    now = datetime(2026, 12, 21, 12, 0, 0)
    first = new_backup_path(tmp_path, now)
    first.mkdir()
    second = new_backup_path(tmp_path, now)
    assert first.name == "chrome.backup-20261221-120000" and second.name == "chrome.backup-20261221-120000-2"
    second.mkdir()
    assert list_backups(tmp_path)[0].created == now  # the suffix still reads as the date


def test_restore_swaps_and_keeps_the_current_theme(tmp_path):
    chrome_with(tmp_path / "chrome", "current", "New")
    old = chrome_with(tmp_path / "chrome.backup-20261201-100000", "old", "Old")
    set_pinned(old, True)
    run(build_restore_plan(tmp_path, old, now=datetime(2026, 12, 21, 12, 0)))
    assert (tmp_path / "chrome" / "userChrome.css").read_text() == "old"
    assert not (tmp_path / "chrome" / PIN_FILE).exists()  # the pin stays with the backup it was on
    [kept] = list_backups(tmp_path)
    assert kept.name == "chrome.backup-20261221-120000" and kept.theme.title == "New"
    # and back again: a restore can always be undone
    run(build_restore_plan(tmp_path, kept.path, now=datetime(2026, 12, 21, 12, 5)))
    assert (tmp_path / "chrome" / "userChrome.css").read_text() == "current"


def test_restore_without_keeping_and_without_a_chrome_folder(tmp_path):
    old = chrome_with(tmp_path / "chrome.backup-20261201-100000", "old")
    run(build_restore_plan(tmp_path, old))  # nothing installed now
    assert (tmp_path / "chrome" / "userChrome.css").read_text() == "old" and not backup_folders(tmp_path)
    other = chrome_with(tmp_path / "chrome.backup-20261202-100000", "other")
    run(build_restore_plan(tmp_path, other, keep_current=False))
    assert (tmp_path / "chrome" / "userChrome.css").read_text() == "other" and not backup_folders(tmp_path)


def test_restore_refuses_folders_that_are_not_backups(tmp_path):
    (tmp_path / "chrome").mkdir()
    elsewhere = chrome_with(tmp_path / "x" / "chrome.backup-20261201-100000", "x")
    with pytest.raises(ValueError):
        build_restore_plan(tmp_path, elsewhere)
    with pytest.raises(ValueError):
        build_restore_plan(tmp_path, tmp_path / "chrome")


def test_restore_puts_the_themes_prefs_back(tmp_path):
    theme = tmp_path / "theme"
    theme.mkdir()
    (theme / "userChrome.css").write_text("a")
    (theme / "user.js").write_text('user_pref("theme.a.option", true);\n')
    profile = tmp_path / "p"
    profile.mkdir()
    run(build_install_plan(InstallOptions(theme, profile, theme_user_js=theme / "user.js")))
    assert 'theme.a.option' in (profile / "chrome" / PREFS_FILE).read_text()
    # a second theme without that pref replaces it, then the first comes back
    (theme / "user.js").write_text('user_pref("theme.b.option", 1);\n')
    run(build_install_plan(InstallOptions(theme, profile, theme_user_js=theme / "user.js"),
                           now=datetime(2026, 12, 21)))
    text = (profile / "user.js").read_text()
    assert "theme.b.option" in text and "theme.a.option" not in text
    [backup] = list_backups(profile)
    run(build_restore_plan(profile, backup.path))
    text = (profile / "user.js").read_text()
    assert "theme.a.option" in text and "theme.b.option" not in text and text.count(BLOCK_START) == 1


def test_back_up_now_copies_and_respects_the_limit(tmp_path):
    chrome_with(tmp_path / "chrome", "current")
    for stamp in ("20260101-000000", "20260201-000000"):
        chrome_with(tmp_path / f"chrome.backup-{stamp}", stamp)
    set_pinned(tmp_path / "chrome.backup-20260101-000000", True)
    run(build_backup_plan(tmp_path, keep=1, now=datetime(2026, 12, 21)))
    names = [p.name for p in backup_folders(tmp_path)]
    # the pinned one stays, the oldest unpinned one makes room
    assert names == ["chrome.backup-20260101-000000", "chrome.backup-20261221-000000"]
    assert (tmp_path / "chrome" / "userChrome.css").read_text() == "current"  # untouched
    assert len(build_backup_plan(tmp_path / "nothing")) == 0


def test_install_limit_skips_pinned_backups(tmp_path):
    theme = chrome_with(tmp_path / "theme", "t")
    profile = tmp_path / "p"
    for stamp in ("20260101-000000", "20260201-000000", "20260301-000000"):
        chrome_with(profile / f"chrome.backup-{stamp}", stamp)
    set_pinned(profile / "chrome.backup-20260101-000000", True)
    chrome_with(profile / "chrome", "current")
    run(build_install_plan(InstallOptions(theme, profile, keep_backups=2), now=datetime(2026, 12, 20)))
    assert [p.name for p in backup_folders(profile)] == [
        "chrome.backup-20260101-000000", "chrome.backup-20260301-000000", "chrome.backup-20261220-000000"]


def test_delete_only_touches_this_profiles_backups(tmp_path):
    a = chrome_with(tmp_path / "chrome.backup-20260101-000000", "a")
    stranger = chrome_with(tmp_path / "other" / "chrome.backup-20260101-000000", "b")
    plan = build_delete_plan(tmp_path, [a, stranger, tmp_path / "chrome"])
    assert len(plan) == 1
    run(plan)
    assert not a.exists() and stranger.exists()


def test_remove_can_keep_a_backup(tmp_path):
    chrome_with(tmp_path / "chrome", "current", "Mine")
    run(build_remove_plan(tmp_path, keep_backup=True, now=datetime(2026, 12, 21)))
    assert not (tmp_path / "chrome").exists()
    [kept] = list_backups(tmp_path)
    assert kept.theme.title == "Mine"
