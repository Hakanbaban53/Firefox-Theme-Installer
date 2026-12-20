"""Sorting, preview button, page transitions, credits and small windows."""
import json
import threading
import time

import pytest

pytest.importorskip("PySide6.QtWidgets")  # UI tests: skipped where Qt isn't installed

from firefox_theme_installer.core.catalog import ThemeCatalog
from firefox_theme_installer.core.downloader import ThemeFiles
from helpers import wait

STORE = [
    {"title": "Old but loved", "slug": "old", "repository": "https://github.com/ann/old",
     "screenshots": [{"src": "/a/1.png"}, {"src": "/a/2.png"}],
     "stats": {"stars": 900, "updatedAt": "2024-01-01T00:00:00Z", "accessible": True}},
    {"title": "Brand new", "slug": "new", "repository": "https://github.com/ben/new",
     "stats": {"stars": 2, "updatedAt": "2026-12-19T00:00:00Z", "accessible": False}},
]


def picker_with(ctx, win, entries):
    from firefox_theme_installer.ui.dialogs.theme_picker import ThemePickerDialog

    ctx.catalog = ThemeCatalog.from_json(entries)
    return ThemePickerDialog(ctx, win)


def titles(picker):
    return [picker.table.item(r, 0).text() for r in range(picker.table.rowCount())]


def test_sort_box_orders_and_is_remembered(env):
    qapp, ctx, win, *_ = env
    d = picker_with(ctx, win, STORE + [{"title": "Aardvark", "repository": "https://github.com/c/a"}])
    assert titles(d) == ["Old but loved", "Brand new", "Aardvark"]  # the store's order
    d.sort_box.setCurrentIndex(d.sort_box.findData("updated"))
    assert titles(d)[:2] == ["Brand new", "Old but loved"]
    d.sort_box.setCurrentIndex(d.sort_box.findData("stars"))
    assert titles(d) == ["Old but loved", "Brand new", "Aardvark"]
    d._sort_clicked(0)  # the Title header
    assert titles(d) == ["Aardvark", "Brand new", "Old but loved"]
    assert d.sort_box.currentData() == "title"
    assert ctx.settings.get("picker_sort") == "title"
    assert picker_with(ctx, win, STORE).sort_key == "title"  # reopened with the saved order


def test_picker_shows_stars_dates_and_warns_about_unreachable(env):
    qapp, ctx, win, *_ = env
    d = picker_with(ctx, win, STORE)
    assert d.table.item(0, 2).text() == "900"
    assert d.table.item(0, 3).text()  # a date
    assert "couldn't reach" in d.table.item(1, 0).toolTip()


def test_picker_hides_columns_when_narrow(env):
    qapp, ctx, win, *_ = env
    d = picker_with(ctx, win, STORE)
    d.resize(540, 600)
    d.show()
    qapp.processEvents()
    assert d.table.isColumnHidden(1) and d.table.isColumnHidden(3)
    d.resize(1000, 600)
    qapp.processEvents()
    assert not d.table.isColumnHidden(1) and not d.table.isColumnHidden(3)
    d.close()


def test_details_credit_the_author_and_store(env):
    qapp, ctx, win, *_ = env
    from PySide6.QtWidgets import QLabel, QPushButton

    from firefox_theme_installer.ui.dialogs.theme_detail import ThemeDetailDialog

    theme = ThemeCatalog.from_json(STORE).get("Old but loved")
    d = ThemeDetailDialog(ctx, theme, win)
    texts = " ".join(lbl.text() for lbl in d.findChildren(QLabel))
    assert "https://github.com/ann" in texts and "900 stars" in texts and "FirefoxCSS-Store" in texts
    buttons = {b.text().strip() for b in d.findChildren(QPushButton)}
    assert {"Store page", "Repository"} <= buttons
    assert d.counter.text() == "1 / 2"
    d._show(1)
    assert d.counter.text() == "2 / 2"
    d._show(2)  # wraps around
    assert d.counter.text() == "1 / 2"


def test_page_change_never_shows_two_pages(env):
    qapp, ctx, win, *_ = env
    stack = win.stack
    win.show_page("settings")
    anim = stack._anim
    assert anim is not None and stack._overlay is not None
    anim.pause()  # step the clock by hand; on a slow runner the real one would finish the slide mid-loop
    for ms in (0, 60, 120, 170, 200, 260):
        anim.setCurrentTime(ms)
        qapp.processEvents()
        visible = [stack.widget(i) for i in range(stack.count()) if stack.widget(i).isVisible()]
        assert visible == []  # only the overlay's single picture is on screen
    win.show_page("home")  # interrupt: the first slide ends at once
    win.show_page("install")
    assert wait(qapp, lambda: stack._anim is None)
    assert win.current_page() == "install" and stack._overlay is None
    assert stack.currentWidget().isVisible()


class FakePreview:
    def __init__(self, **kwargs):
        self.stopped = threading.Event()

    def run(self, log=None):
        self.stopped.wait(10)
        return 0

    def stop(self):
        self.stopped.set()


def test_preview_button_closes_the_running_preview(env, monkeypatch):
    qapp, ctx, win, profile, theme_dir = env
    from firefox_theme_installer.ui.pages import install as install_page

    monkeypatch.setattr(install_page, "PreviewSession", FakePreview)
    from firefox_theme_installer.core.catalog import Theme

    win.show_page("install", theme=Theme("T", "https://github.com/a/t"), files=ThemeFiles("userChrome.css", theme_dir))
    page = win.pages["install"]
    page.preview_button.click()
    assert ctx.preview is not None
    assert page.preview_button.text().strip() == "Close Preview"
    assert not page.install_button.isEnabled()
    assert not ctx.busy  # an open preview doesn't block the language or look switch
    page.preview_button.click()  # Close Preview
    assert wait(qapp, lambda: ctx.preview is None)
    assert page.preview_button.text().strip() == "Preview Theme"


def test_quitting_closes_the_preview(env, monkeypatch):
    qapp, ctx, win, *_ = env
    preview = FakePreview()
    ctx.preview = preview
    win.quit_without_asking()
    assert preview.stopped.is_set()


def test_small_window_gets_compact_side_panel_and_stacked_cards(env):
    qapp, ctx, win, *_ = env
    win.resize(760, 600)
    qapp.processEvents()
    assert win.sidebar.compact and win.sidebar.width() == 80
    assert win.pages["home"].narrow
    from PySide6.QtWidgets import QBoxLayout

    assert win.pages["home"].info_row.direction() == QBoxLayout.TopToBottom
    win.resize(1200, 760)
    qapp.processEvents()
    assert not win.sidebar.compact and not win.pages["home"].narrow


def test_home_says_download_not_install(env):
    qapp, ctx, win, *_ = env
    from firefox_theme_installer.core.catalog import Theme

    home = win.pages["home"]
    home.set_theme(Theme("T", "https://github.com/a/t"))
    assert home.get_button.text().strip() == "Download Theme"
    assert home.install_button.text().strip() == "Next"
    home._progress(("bytes", 512, 1024))
    assert "50%" in home.status.text.text()


def test_download_progress_reports_are_throttled(tmp_path, monkeypatch):
    from firefox_theme_installer.ui.pages import home as home_page

    reports = []

    class FakeDownloader:
        def __init__(self, theme, themes_dir):
            pass

        def process(self, clean=False, progress=None):
            for done in range(0, 1_000_001, 1000):
                progress(done, 1_000_000)
            return "files"

    monkeypatch.setattr(home_page, "ThemeDownloader", FakeDownloader)
    monkeypatch.setattr(home_page.autoconfig, "load_manifest", lambda d: {})
    monkeypatch.setattr(home_page.autoconfig, "ensure_files", lambda d, m: None)
    from firefox_theme_installer.core.platform import get_platform

    platform = get_platform("linux", env={"XDG_CACHE_HOME": str(tmp_path)}, home=tmp_path)
    assert home_page.fetch_theme(platform, None, False, reports.append) == "files"
    byte_reports = [r for r in reports if r[0] == "bytes"]
    assert 90 <= len(byte_reports) <= 102  # about once per percent, not 1001 times
    assert json.dumps(byte_reports[-1]) == json.dumps(["bytes", 1_000_000, 1_000_000])
    time.sleep(0)
