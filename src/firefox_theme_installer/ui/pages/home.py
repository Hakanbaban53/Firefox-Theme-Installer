from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QDate, QLocale, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ...core import autoconfig
from ...core.backups import backup_folders
from ...core.cache import human_size
from ...core.catalog import Theme, ThemeCatalog
from ...core.downloader import ThemeDownloader, ThemeFiles
from ...core.installer import detect_installed_theme
from ...core.profiles import find_default_profile
from ..actions import choose_import, export_installed, import_from
from ..dialogs.backups import BackupsDialog
from ..dialogs.theme_picker import ThemePickerDialog
from ..widgets import StateLine, Toggle, button, card, divider, icon_tile, label, soft_shadow
from . import Page


def newer_in_cached_list(catalog_file: Path, theme: Theme, installed_at) -> Theme | None:
    """Look in the theme list saved by the last visit to the store (no
    download here; the list refreshes when the store is opened)."""
    try:
        catalog = ThemeCatalog.from_json(json.loads(Path(catalog_file).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None
    return catalog.newer_version(theme, installed_at)


def fetch_theme(platform, theme: Theme, clean: bool, report):
    """Worker: script-loader files, then the theme itself."""
    report(("stage", "getting_files"))
    manifest = autoconfig.load_manifest(platform.cache_dir)
    autoconfig.ensure_files(platform.autoconfig_dir, manifest)  # best effort
    report(("stage", "downloading"))
    last = [-1]

    def progress(done: int, total: int):
        step = done * 100 // total if total else done // (256 * 1024)  # percent, or every 256 KB
        if step != last[0]:
            last[0] = step
            report(("bytes", done, total))

    return ThemeDownloader(theme, platform.themes_dir).process(clean=clean, progress=progress)


class HomePage(Page):
    step = 0

    def __init__(self, ctx, window):
        tr = ctx.tr
        super().__init__(ctx, window, tr("home.header"), tr("home.subtitle"))
        self.theme: Theme | None = None
        self.files: ThemeFiles | None = None

        self.layout_.addWidget(self._theme_card())
        self.info_row = self._info_row()
        self.layout_.addLayout(self.info_row)
        self.layout_.addStretch()

        # actions -----------------------------------------------------------
        self.remove_button = button(tr("nav.remove"), "trash", "secondary")
        self.remove_button.clicked.connect(lambda: window.show_page("remove"))
        # This step only downloads; installing happens two pages later.
        self.install_button = button(tr("nav.next"), "arrow-right", "primary", icon_right=True)
        self.install_button.setToolTip(tr("home.next_tip"))
        self.install_button.setEnabled(False)
        self.install_button.clicked.connect(self.go_install)
        self.bottom_bar([self.exit_button(), self.remove_button, self.install_button], show_os=False)
        self.refresh_current()

    # building blocks -------------------------------------------------
    def _theme_card(self) -> QFrame:
        """Selected theme, Select Theme / Import, and the download status line."""
        ctx, tr = self.ctx, self.ctx.tr
        theme_card, tl = card(margins=(22, 22, 22, 18), spacing=16)
        soft_shadow(theme_card)
        top = QHBoxLayout()
        top.setSpacing(16)
        self.tile = icon_tile("palette", 60)
        top.addWidget(self.tile, 0, Qt.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(4)
        self.eyebrow = label(tr.caps("home.select_theme"), "Eyebrow")
        self.theme_name = label(tr("home.please_select"), "ThemeName")
        self.theme_sub = label(tr("home.no_theme_hint"), "Muted", wrap=True)
        info.addWidget(self.eyebrow)
        info.addWidget(self.theme_name)
        info.addWidget(self.theme_sub)
        top.addLayout(info, 1)
        self.select_button = button(tr("home.select_theme"), "brush", "secondary")
        self.select_button.clicked.connect(self.select_theme)
        self.import_button = button(tr("home.import"), "package", "ghost", tr("home.import_tip"))
        self.import_button.clicked.connect(lambda: choose_import(ctx, self, self._imported))
        actions = QVBoxLayout()
        actions.setSpacing(6)
        actions.addWidget(self.select_button)
        actions.addWidget(self.import_button)
        top.addLayout(actions)
        tl.addLayout(top)
        self.divider = divider()
        tl.addWidget(self.divider)

        self.status_row = QWidget()
        status = QHBoxLayout(self.status_row)
        status.setContentsMargins(0, 0, 0, 0)
        status.setSpacing(12)
        self.status = StateLine()
        self.status.set(tr("home.please_select"))
        state_col = QVBoxLayout()
        state_col.setSpacing(2)
        state_col.addWidget(self.status)
        self.error_detail = label("", "Faint", wrap=True)
        self.error_detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.error_detail.hide()
        state_col.addWidget(self.error_detail)
        status.addLayout(state_col, 1)
        self.clean_box = Toggle(tr("home.clean_install"))
        self.clean_box.setToolTip(tr("home.clean_install_tip"))
        self.recheck = button("", "refresh", "icon", tr("home.recheck"))
        self.recheck.clicked.connect(self.get_theme)
        self.get_button = button(tr("home.get_files"), "download", "primary")
        self.get_button.clicked.connect(self.get_theme)
        for w in (self.clean_box, self.recheck, self.get_button):
            status.addWidget(w)
            w.hide()
        tl.addWidget(self.status_row)
        self.divider.hide()
        self.status_row.hide()
        self.eyebrow.hide()
        return theme_card

    def _info_row(self) -> QHBoxLayout:
        """Detected OS and current theme (with export)."""
        ctx, tr = self.ctx, self.ctx.tr
        row = QHBoxLayout()
        row.setSpacing(16)
        os_card, ol = card(margins=(18, 16, 18, 16), vertical=False, spacing=14)
        ol.addWidget(icon_tile("monitor", 44, gradient=False))
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label(tr.caps("home.os_label").rstrip(":： "), "Eyebrow"))
        os_name = QHBoxLayout()
        os_name.setSpacing(8)
        logo = QLabel()
        logo.setPixmap(QPixmap(ctx.asset(ctx.platform.icon)).scaled(18, 20, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        os_name.addWidget(logo)
        os_name.addWidget(label(ctx.platform.display_name, "CardTitle"))
        os_name.addStretch()
        col.addLayout(os_name)
        ol.addLayout(col, 1)
        row.addWidget(os_card, 1)

        cur_card, cl = card(margins=(18, 16, 18, 16), vertical=False, spacing=14)
        cl.addWidget(icon_tile("layers", 44, gradient=False))
        col2 = QVBoxLayout()
        col2.setSpacing(2)
        col2.addWidget(label(tr.caps("installed.title"), "Eyebrow"))
        self.current = label("", "CardTitle", wrap=True)
        col2.addWidget(self.current)
        # the store lists a newer version of the installed theme
        self.update_link = button(tr("home.update_available"), "sparkles", "link")
        self.update_link.clicked.connect(self._use_update)
        self.update_link.hide()
        col2.addWidget(self.update_link, 0, Qt.AlignLeft)
        cl.addLayout(col2, 1)
        self.backups_button = button("", "history", "icon", tr("backups.open_tip"))
        self.backups_button.clicked.connect(self._open_backups)
        cl.addWidget(self.backups_button, 0, Qt.AlignVCenter)
        self.export_button = button("", "upload", "icon", tr("export.tip"))
        self.export_button.clicked.connect(self._export_current)
        cl.addWidget(self.export_button, 0, Qt.AlignVCenter)
        row.addWidget(cur_card, 1)
        return row

    # ------------------------------------------------------------------
    def on_narrow(self, narrow: bool):
        # the OS and current-theme cards stack instead of sitting side by side
        self.info_row.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)

    def enter(self, **_):
        self.refresh_current()

    def refresh_current(self):
        tr = self.ctx.tr
        self.profile = find_default_profile(self.ctx.platform)
        state = detect_installed_theme(self.profile)
        self.export_button.setVisible(state.state != "none")
        self.backups_button.setVisible(bool(self.profile) and bool(backup_folders(self.profile)))
        self.update = None
        if state.state == "known":
            self.current.setText(state.theme.title)
            self.update = newer_in_cached_list(self.ctx.platform.catalog_file, state.theme, state.installed_at)
        else:
            self.current.setText(tr("installed.unknown" if state.state == "unknown" else "installed.none"))
        if self.update is not None and self.update.updated_date:
            d = self.update.updated_date
            date = QLocale(tr.lang).toString(QDate(d.year, d.month, d.day), QLocale.ShortFormat)
            self.update_link.setToolTip(tr("home.update_tip", date=date))
        self.update_link.setVisible(self.update is not None)

    def _open_backups(self):
        if self.profile:
            BackupsDialog(self.ctx, self.profile, self, on_change=self.refresh_current).exec()

    def _use_update(self):
        """Select the store's newer version and download it fresh."""
        if self.update is None:
            return
        self.set_theme(self.update)
        self.clean_box.setChecked(True)

    def select_theme(self):
        dialog = ThemePickerDialog(self.ctx, self)
        if dialog.exec() and dialog.selected:
            self.set_theme(dialog.selected)

    def _export_current(self):
        if self.profile:
            export_installed(self.ctx, self, self.profile)

    def import_file(self, path):
        """Import a theme zip (from the button or a file dropped on the window)."""
        import_from(self.ctx, self, path, self._imported)

    def _imported(self, theme: Theme, files: ThemeFiles):
        self.set_theme(theme)
        self._done(files)
        self.get_button.hide()

    def clear(self):
        """Back to 'nothing selected' (used when the download cache is cleared)."""
        tr = self.ctx.tr
        self.theme = self.files = None
        self.theme_name.setText(tr("home.please_select"))
        self.theme_sub.setText(tr("home.no_theme_hint"))
        self.theme_sub.setToolTip("")
        for w in (self.eyebrow, self.divider, self.status_row):
            w.hide()
        self.install_button.setEnabled(False)

    def set_theme(self, theme: Theme):
        tr = self.ctx.tr
        self.theme, self.files = theme, None
        self.eyebrow.setText(tr.caps("home.selected_text"))
        for w in (self.eyebrow, self.divider, self.status_row):
            w.show()
        self.theme_name.setText(theme.title)
        sub = theme.description or theme.link
        # keep the card two lines tall even for long store descriptions
        self.theme_sub.setText(sub if len(sub) <= 160 else sub[:157].rstrip() + "…")
        self.theme_sub.show()
        self.theme_sub.setToolTip(f"{theme.description}\n{theme.link}".strip())
        self.error_detail.hide()
        self.status.set(tr("home.selected_text"), "accent", "sparkles")
        self.get_button.setText(tr("home.get_files"))
        self.get_button.setEnabled(True)
        for w in (self.get_button, self.clean_box):
            w.show()
        self.recheck.hide()
        self.install_button.setEnabled(False)

    def get_theme(self):
        if not self.theme:
            return
        tr = self.ctx.tr
        for w in (self.install_button, self.select_button, self.recheck, self.get_button, self.clean_box):
            w.setEnabled(False)
        self.status.busy(tr("home.getting_files"))
        self.error_detail.hide()
        # The switch stays bound to the same widget for every run; the old
        # code replaced its variable after the first download, so "Clean
        # Install" stopped working until restart.
        clean = self.clean_box.isChecked()
        self.ctx.run(
            fetch_theme, self.ctx.platform, self.theme, clean,
            on_progress=self._progress, on_done=self._done, on_error=self._failed,
        )

    def _progress(self, msg):
        tr = self.ctx.tr
        if msg == ("stage", "downloading"):
            self.status.busy(tr("home.downloading_text"))
        elif isinstance(msg, tuple) and msg[0] == "bytes":
            _, done, total = msg
            amount = f"{done * 100 // total}%" if total else human_size(done)
            self.status.busy(f"{tr('home.downloading_text')} {amount}")

    def _done(self, files: ThemeFiles):
        tr = self.ctx.tr
        self.files = files
        key = "home.theme_ok" if files.kind == "userChrome.css" else "home.theme_content_only"
        self.status.set(f"{tr(key)}. {tr('home.ready')}", "ok")
        self.clean_box.setChecked(False)
        self.get_button.hide()
        self.clean_box.hide()
        self.recheck.setVisible(bool(self.theme and self.theme.link))
        self._unlock()
        self.install_button.setEnabled(True)

    def _failed(self, error: str):
        tr = self.ctx.tr
        self.files = None
        no_data = "userChrome.css" in error
        self.status.set(tr("home.no_theme_data") if no_data else tr("home.download_failed"), "error")
        if not no_data:  # the technical reason, short, full text on hover
            self.error_detail.setText(error if len(error) <= 180 else error[:177] + "…")
            self.error_detail.setToolTip(error)
            self.error_detail.show()
        self.get_button.setText(tr("picker.retry"))
        self.get_button.show()
        self.clean_box.show()
        self._unlock()

    def _unlock(self):
        for w in (self.select_button, self.recheck, self.get_button, self.clean_box):
            w.setEnabled(True)

    def state(self):
        """What the user picked, to carry over when the UI is rebuilt."""
        return self.theme, self.files

    def restore(self, theme, files):
        if theme is not None:
            self.set_theme(theme)
            if files is not None:
                self._done(files)

    def go_install(self):
        if self.files and self.theme:
            self.window_.show_page("install", theme=self.theme, files=self.files)
