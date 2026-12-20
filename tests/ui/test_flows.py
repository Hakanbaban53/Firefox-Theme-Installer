"""Build the real windows offscreen and drive one install through the UI."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from firefox_theme_installer.core.catalog import Theme  # noqa: E402
from firefox_theme_installer.core.downloader import ThemeFiles  # noqa: E402
from firefox_theme_installer.core.settings import Settings  # noqa: E402
from helpers import wait  # noqa: E402


def test_install_flow(env):
    qapp, ctx, win, profile, theme_dir = env
    theme = Theme("T1", "https://github.com/a/t1")
    home = win.pages["home"]
    home.set_theme(theme)
    home._done(ThemeFiles("userChrome.css", theme_dir))
    assert home.install_button.isEnabled()
    home.install_button.click()
    page = win.pages["install"]
    assert wait(qapp, lambda: page.install_button.isEnabled())
    assert page.installed.label.text() == "No Installed Theme Detected"
    page.install_button.click()
    status = win.pages["status"]
    assert wait(qapp, lambda: status.finish.isEnabled())
    assert status.ok, status.output.toPlainText()
    assert (profile / "chrome" / "userChrome.css").read_text() == "/* hi */"
    win.show_page("install")
    assert page.installed.label.text() == "T1"


def test_picker_loads_cached_catalog(env):
    qapp, ctx, win, *_ = env
    from firefox_theme_installer.ui.dialogs.theme_picker import ThemePickerDialog
    d = ThemePickerDialog(ctx, win)
    assert wait(qapp, lambda: d.catalog is not None)
    assert d.table.rowCount() == 15 and d.pages == 2
    d.search.setText("T1")
    assert d.table.rowCount() == 11  # T1, T10..T19
    d.table.selectRow(0)
    d.accept_selection()
    assert d.selected.title == "T1"
    d2 = ThemePickerDialog(ctx, win)
    d2._toggle_custom(True)
    d2.custom_url.setText("https://evil.com/github.com/a/b")
    d2.accept_selection()
    assert d2.selected is None and d2.message.text()


def test_remove_flow(env):
    qapp, ctx, win, profile, _ = env
    (profile / "chrome").mkdir()
    (profile / "chrome" / "userChrome.css").write_text("x")
    win.show_page("remove")
    page = win.pages["remove"]
    assert "Unknown" in page.installed.label.text()
    page.remove_button.click()
    status = win.pages["status"]
    assert wait(qapp, lambda: status.finish.isEnabled())
    assert status.ok and not (profile / "chrome").exists()


def test_language_switch_rebuilds_ui(env):
    qapp, ctx, win, *_ = env
    win.language.setCurrentIndex(1)  # Türkçe
    assert ctx.tr.lang == "tr"
    assert win.pages["home"].select_button.text().strip() == "Tema Seç"
    assert Settings(ctx.platform.settings_file).language({}) == "tr"


def test_invalid_profile_blocks_install(env):
    qapp, ctx, win, profile, theme_dir = env
    win.show_page("install", theme=Theme("T", "https://github.com/a/t"),
                  files=ThemeFiles("userChrome.css", theme_dir))
    page = win.pages["install"]
    page.inputs.edit_box.setChecked(True)
    page.inputs.profile_edit.setText(str(profile / "nope"))
    assert not page.install_button.isEnabled()
    assert page.inputs.invalid.isVisibleTo(page)


def test_csl_requires_program_folder(env):
    qapp, ctx, win, profile, theme_dir = env
    win.show_page("install", theme=Theme("T", "https://github.com/a/t"),
                  files=ThemeFiles("userChrome.css", theme_dir))
    page = win.pages["install"]
    page.inputs.app_edit.setPlaceholderText("/no/firefox/here")
    page.inputs.validate()
    assert page.inputs.valid  # not needed without the script loader
    page.inputs.csl_box.setChecked(True)
    assert not page.inputs.valid and not page.install_button.isEnabled()


def test_picker_empty_search_is_not_a_network_error(env):
    qapp, ctx, win, *_ = env
    from firefox_theme_installer.ui.dialogs.theme_picker import ThemePickerDialog
    d = ThemePickerDialog(ctx, win)
    assert wait(qapp, lambda: d.catalog is not None)
    d.search.setText("zzz-nothing")
    assert d.message.text() == ctx.tr("picker.no_match")
    # second dialog reuses the loaded list straight away
    d2 = ThemePickerDialog(ctx, win)
    assert d2.catalog is not None and d2.table.rowCount() == 15


def test_remove_with_nothing_installed(env):
    qapp, ctx, win, profile, _ = env
    win.show_page("remove")
    win.pages["remove"].remove_button.click()
    status = win.pages["status"]
    assert wait(qapp, lambda: status.finish.isEnabled())
    assert status.nothing and status.action.text.text() == ctx.tr("status.nothing")
    assert status.title.text() == ctx.tr("status.header_remove")


def test_language_switch_keeps_selected_theme(env):
    qapp, ctx, win, profile, theme_dir = env
    home = win.pages["home"]
    home.set_theme(Theme("Kept", "https://github.com/a/kept"))
    home._done(ThemeFiles("userChrome.css", theme_dir))
    win.language.setCurrentIndex(2)  # zh_CN
    new_home = win.pages["home"]
    assert new_home is not home
    assert new_home.theme.title == "Kept" and new_home.install_button.isEnabled()
