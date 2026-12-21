"""Backups window, the backups button, the open-Firefox note and the store update link."""
import json
import os

import pytest

pytest.importorskip("PySide6.QtWidgets")  # UI tests: skipped where Qt isn't installed

from firefox_theme_installer.core.backups import backup_folders, list_backups, set_pinned
from firefox_theme_installer.core.catalog import Theme
from helpers import wait


def chrome(folder, css, title=None, updated=None):
    folder.mkdir(parents=True)
    (folder / "userChrome.css").write_text(css)
    if title:
        theme = Theme(title, f"https://github.com/a/{title.lower()}", slug=title.lower(), updated=updated)
        (folder / "selected_theme_data.json").write_text(json.dumps(theme.to_dict()))


def answer(monkeypatch, value=True):
    from firefox_theme_installer.ui.dialogs import backups

    def fake_exec(dialog):
        dialog.choice = value
        return 1
    monkeypatch.setattr(backups.MessageDialog, "exec", fake_exec)


def dialog_for(ctx, win, profile):
    from firefox_theme_installer.ui.dialogs.backups import BackupsDialog

    changed = []
    d = BackupsDialog(ctx, profile, win, on_change=lambda: changed.append(1))
    return d, changed


def row_titles(qapp, d):
    """Titles of the rows on screen (rows from an earlier refresh are being deleted)."""
    from PySide6.QtWidgets import QFrame, QLabel

    qapp.processEvents()
    rows = d.findChildren(QFrame, "BackupRow")
    return [r.findChild(QLabel, "CardTitle").text() for r in rows if d.rows.indexOf(r) >= 0]


def by_title(profile, title):
    return next(b for b in list_backups(profile) if b.theme and b.theme.title == title)


def test_restore_pin_and_delete_from_the_window(env, monkeypatch):
    qapp, ctx, win, profile, _ = env
    chrome(profile / "chrome", "now", "Current")
    chrome(profile / "chrome.backup-20261201-100000", "old", "Older")
    chrome(profile / "chrome.backup-20261210-100000", "mid", "Middle")
    answer(monkeypatch, True)
    d, changed = dialog_for(ctx, win, profile)
    assert wait(qapp, lambda: len(row_titles(qapp, d)) == 2)
    assert row_titles(qapp, d) == ["Middle", "Older"]  # newest first

    d._restore(by_title(profile, "Older"))
    assert wait(qapp, lambda: (profile / "chrome" / "userChrome.css").read_text() == "old")
    assert wait(qapp, lambda: changed)
    assert wait(qapp, lambda: sorted(row_titles(qapp, d)) == ["Current", "Middle"])  # the current one was kept

    middle = by_title(profile, "Middle")
    d._pin(middle)
    assert (middle.path / ".fti-keep").exists()
    d._delete(by_title(profile, "Current"))
    assert wait(qapp, lambda: [p.name for p in backup_folders(profile)] == [middle.name])
    d.close()


def test_cancel_leaves_everything(env, monkeypatch):
    qapp, ctx, win, profile, _ = env
    chrome(profile / "chrome.backup-20261201-100000", "old", "Older")
    answer(monkeypatch, False)
    d, changed = dialog_for(ctx, win, profile)
    [b] = list_backups(profile)
    d._delete(b)
    d._restore(b)
    qapp.processEvents()
    assert b.path.exists() and not (profile / "chrome").exists() and not changed
    assert not d.backup_now.isEnabled()  # nothing installed to back up
    d.close()


def test_back_up_now(env):
    qapp, ctx, win, profile, _ = env
    chrome(profile / "chrome", "now", "Current")
    d, changed = dialog_for(ctx, win, profile)
    d._backup_now()
    assert wait(qapp, lambda: len(backup_folders(profile)) == 1)
    assert (profile / "chrome" / "userChrome.css").exists()
    d.close()


def test_install_page_shows_backups_button(env):
    qapp, ctx, win, profile, _ = env
    page = win.pages["install"]
    page.inputs.profile_edit.setText(str(profile))
    page.profile_changed()
    assert page.installed.backups.isHidden()  # nothing installed, nothing kept
    chrome(profile / "chrome.backup-20261201-100000", "old", "Older")
    set_pinned(profile / "chrome.backup-20261201-100000", True)
    page.profile_changed()
    assert not page.installed.backups.isHidden() and "1" in page.installed.backups.text()


@pytest.mark.skipif(os.name == "nt", reason="lock link is Linux and macOS")
def test_firefox_open_note(env):
    qapp, ctx, win, profile, _ = env
    page = win.pages["remove"]
    page.inputs.profile_edit.setText(str(profile))
    page.profile_changed()
    assert page.firefox_open.isHidden()
    (profile / "lock").symlink_to(f"127.0.1.1:+{os.getpid()}")
    page.profile_changed()
    assert not page.firefox_open.isHidden()


def test_remove_keeps_a_backup_when_asked(env):
    qapp, ctx, win, profile, _ = env
    chrome(profile / "chrome", "now", "Current")
    page = win.pages["remove"]
    page.inputs.profile_edit.setText(str(profile))
    assert page.keep_backup.isChecked()  # follows the backup setting (on by default)
    page.remove()
    assert wait(qapp, lambda: win.pages["status"].finish.isEnabled())
    assert not (profile / "chrome").exists() and len(backup_folders(profile)) == 1


def test_home_offers_the_stores_newer_version(env, monkeypatch):
    qapp, ctx, win, profile, _ = env
    chrome(profile / "chrome", "now", "Shy", updated="2026-12-01T00:00:00Z")
    ctx.platform.catalog_file.write_text(json.dumps([
        {"title": "Shy", "slug": "shy", "repository": "https://github.com/a/shy",
         "stats": {"updatedAt": "2026-12-15T00:00:00Z"}}]))
    home = win.pages["home"]
    monkeypatch.setattr("firefox_theme_installer.ui.pages.home.find_default_profile", lambda _p: profile)
    home.refresh_current()
    assert not home.update_link.isHidden()
    home.update_link.click()
    assert home.theme.title == "Shy" and home.clean_box.isChecked()
    # up to date: no link
    ctx.platform.catalog_file.write_text(json.dumps([
        {"title": "Shy", "slug": "shy", "repository": "https://github.com/a/shy",
         "stats": {"updatedAt": "2026-12-01T00:00:00Z"}}]))
    home.refresh_current()
    assert home.update_link.isHidden()
