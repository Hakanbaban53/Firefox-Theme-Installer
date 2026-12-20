"""Settings page, light/dark switching, import/export from the UI and drag-and-drop."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtCore import QMimeData, QUrl  # noqa: E402

from firefox_theme_installer.core.archive import export_theme  # noqa: E402
from firefox_theme_installer.core.catalog import Theme  # noqa: E402
from firefox_theme_installer.core.downloader import ThemeFiles  # noqa: E402
from firefox_theme_installer.ui import actions, style  # noqa: E402
from helpers import installed_profile, wait  # noqa: E402


def mode_button(win, mode):
    return next(b for b in win.pages["settings"].modes.buttons() if b.property("mode") == mode)


def test_open_settings_and_go_back(env):
    qapp, ctx, win, *_ = env
    win.show_page("install")
    win.open_settings()
    assert win.sidebar.settings_button.isChecked()
    win.pages["settings"].back.click() if hasattr(win.pages["settings"], "back") else win.back_from_settings()
    assert wait(qapp, lambda: win.current_page() == "install")
    assert not win.sidebar.settings_button.isChecked()


def test_theme_mode_switch_rebuilds_in_place(env):
    qapp, ctx, win, *_ = env
    win.open_settings()
    mode_button(win, "light").click()
    assert ctx.settings.get("theme_mode") == "light"
    assert style.LIGHT["BG"] == style.T.BG
    assert win.current_page() == "settings"
    assert mode_button(win, "light").isChecked()  # the rebuilt page shows the saved choice
    mode_button(win, "dark").click()
    assert style.DARK["BG"] == style.T.BG
    assert ctx.settings.get("theme_mode") == "dark"


def test_language_from_settings_keeps_page(env):
    qapp, ctx, win, *_ = env
    win.open_settings()
    combo = win.pages["settings"].language
    combo.setCurrentIndex(combo.findData("tr"))
    assert ctx.tr.lang == "tr" and win.current_page() == "settings"
    win.pages["settings"].language.setCurrentIndex(win.pages["settings"].language.findData("en"))
    assert ctx.tr.lang == "en"


def test_backup_settings_are_saved(env):
    qapp, ctx, win, *_ = env
    page = win.pages["settings"]
    page.backup.setChecked(False)
    assert ctx.settings.get("backup_chrome") is False
    assert not page.keep.isEnabled()
    page.backup.setChecked(True)
    page.keep.setCurrentIndex(page.keep.findData(3))
    assert ctx.settings.get("keep_backups") == 3


def test_install_without_backup_setting(env):
    qapp, ctx, win, profile, theme_dir = env
    (profile / "chrome").mkdir()
    (profile / "chrome" / "old.css").write_text("old")
    ctx.settings.set("backup_chrome", False)
    home = win.pages["home"]
    home.set_theme(Theme("T1", "https://github.com/a/t1"))
    home._done(ThemeFiles("userChrome.css", theme_dir))
    home.install_button.click()
    page = win.pages["install"]
    assert wait(qapp, lambda: page.install_button.isEnabled())
    page.install_button.click()
    status = win.pages["status"]
    assert wait(qapp, lambda: status.finish.isEnabled())
    assert status.ok, status.output.toPlainText()
    assert not (profile / "chrome" / "old.css").exists()
    assert not list(profile.glob("chrome.backup-*"))


def test_import_zip_selects_theme(env, tmp_path):
    qapp, ctx, win, *_ = env
    zip_path = export_theme(installed_profile(tmp_path / "src"), tmp_path / "RealFire.zip", "3.1.0").path
    home = win.pages["home"]
    home.import_file(zip_path)
    assert wait(qapp, lambda: home.files is not None)
    assert home.theme.title == "RealFire"
    assert home.install_button.isEnabled()
    assert home.files.chrome_dir.is_relative_to(ctx.platform.themes_dir)


def test_import_bad_zip_shows_error(env, tmp_path, monkeypatch):
    qapp, ctx, win, *_ = env
    shown = []
    monkeypatch.setattr(actions, "info", lambda ctx, parent, title, text, kind="info": shown.append(kind))
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    win.pages["home"].import_file(bad)
    assert wait(qapp, lambda: shown == ["error"])
    assert win.pages["home"].files is None


def test_export_from_ui(env, tmp_path, monkeypatch):
    qapp, ctx, win, *_ = env
    profile = installed_profile(tmp_path / "src")
    dest = tmp_path / "out" / "mine"  # no .zip: the app adds it
    dest.parent.mkdir()
    monkeypatch.setattr(actions.QFileDialog, "getSaveFileName", lambda *a, **k: (str(dest), ""))
    shown = []
    monkeypatch.setattr(actions, "info", lambda ctx, parent, title, text, kind="info": shown.append(kind))
    actions.export_installed(ctx, win, profile)
    assert wait(qapp, lambda: shown == ["info"])
    assert (tmp_path / "out" / "mine.zip").is_file()


def _drop_event(paths):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(p)) if not str(p).startswith("http") else QUrl(str(p)) for p in paths])
    return SimpleNamespace(mimeData=lambda: data)


def test_only_one_local_zip_is_accepted_on_drop(env, tmp_path):
    qapp, ctx, win, *_ = env
    zip_path = tmp_path / "a.zip"
    assert Path(win._dropped_zip(_drop_event([zip_path]))) == zip_path  # Qt returns forward slashes
    assert win._dropped_zip(_drop_event([tmp_path / "a.txt"])) is None
    assert win._dropped_zip(_drop_event([zip_path, tmp_path / "b.zip"])) is None
    assert win._dropped_zip(_drop_event(["https://example.com/a.zip"])) is None


def test_clear_downloads_waits_for_running_work(env, monkeypatch):
    qapp, ctx, win, *_ = env
    from firefox_theme_installer.ui.pages import settings as settings_page
    shown = []
    monkeypatch.setattr(settings_page, "info", lambda ctx, parent, title, text, kind="info": shown.append(kind))
    busy = SimpleNamespace(running=True, light=False)
    ctx.tasks.append(busy)
    try:
        win.pages["settings"]._clear()
    finally:
        ctx.tasks.remove(busy)
    assert shown == ["warning"]


def test_light_tasks_do_not_block_switching(env):
    qapp, ctx, win, *_ = env
    ctx.tasks.append(SimpleNamespace(running=True, light=True))
    try:
        assert not ctx.busy
    finally:
        ctx.tasks.pop()


def test_theme_list_sits_inside_its_rounded_frame(env):
    qapp, ctx, win, *_ = env
    from firefox_theme_installer.ui.dialogs.theme_picker import ThemePickerDialog
    d = ThemePickerDialog(ctx, win)
    frame = d.table.parentWidget()
    assert frame.objectName() == "TableFrame"
    m = frame.layout().contentsMargins()
    assert min(m.left(), m.top(), m.right(), m.bottom()) >= 5  # clear of the 14px corner curve


def test_popups_get_round_see_through_corners(env):
    qapp, ctx, win, *_ = env
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QComboBox, QMenu, QStyledItemDelegate

    menu = QMenu(win)
    menu.addAction("one")
    menu.ensurePolished()
    assert menu.testAttribute(Qt.WA_TranslucentBackground)

    combo = win.pages["settings"].language
    assert isinstance(combo, QComboBox)
    assert combo.view().window().testAttribute(Qt.WA_TranslucentBackground)
    assert isinstance(combo.itemDelegate(), QStyledItemDelegate)
    combo.showPopup()
    qapp.processEvents()
    view = combo.view()
    rects = [view.visualRect(view.model().index(i, 0)) for i in range(combo.count())]
    assert all(rects[i].bottom() < rects[i + 1].top() for i in range(len(rects) - 1))  # rows do not overlap
    combo.hidePopup()


def test_qt_texts_follow_the_app_language(qapp):
    from PySide6.QtCore import QCoreApplication

    from firefox_theme_installer.ui.appearance import set_qt_language

    assert set_qt_language(qapp, "tr")
    assert QCoreApplication.translate("QLineEdit", "&Copy") != "&Copy"
    assert set_qt_language(qapp, "en")
    assert QCoreApplication.translate("QLineEdit", "&Copy") == "&Copy"
