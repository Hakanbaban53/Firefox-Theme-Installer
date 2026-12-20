from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from ... import __version__
from ...core.cache import clear_downloads, downloads_size, human_size
from ...core.catalog import STORE_SITE, ThemeCatalog
from ...core.i18n import LANGUAGES
from ...core.updates import ISSUES_PAGE, PROJECT_PAGE, check_for_update
from .. import style
from ..actions import open_folder
from ..icons import app_icon
from ..widgets import FlowLayout, MessageDialog, Toggle, button, card, divider, icon_tile, info, label
from . import Page

FX_AUTOCONFIG_PAGE = "https://github.com/MrOtherGuy/fx-autoconfig"
KEEP_CHOICES = (0, 10, 5, 3, 1)  # 0 = all


def section(icon_name: str, title: str):
    frame, lay = card(margins=(22, 18, 22, 18), spacing=12)
    head = QHBoxLayout()
    head.setSpacing(12)
    head.addWidget(icon_tile(icon_name, 34, gradient=False))
    head.addWidget(label(title, "CardTitle"))
    head.addStretch()
    lay.addLayout(head)
    return frame, lay


def row(lay, title: str, control: QWidget, hint: str | None = None):
    """A setting line: title (and a small hint under it) on the left, the control on the right.

    Returns the hint label, so pages can change its text later."""
    line = QHBoxLayout()
    line.setSpacing(12)
    text = QVBoxLayout()
    text.setSpacing(2)
    text.addWidget(label(title))
    hint_label = None
    if hint is not None:
        hint_label = label(hint, "Faint", wrap=True)
        text.addWidget(hint_label)
    line.addLayout(text, 1)
    line.addWidget(control, 0, Qt.AlignVCenter)
    lay.addLayout(line)
    return hint_label


def load_fresh_catalog(cache_file, report):
    return ThemeCatalog.load(cache_file, force=True)


def run_update_check(report):
    return check_for_update(__version__)


def run_size(platform, report):
    return downloads_size(platform)


def run_clear(platform, report):
    return clear_downloads(platform)


class SettingsPage(Page):
    step = None  # not part of the install steps

    def __init__(self, ctx, window):
        tr = ctx.tr
        super().__init__(ctx, window, tr("settings.title"), tr("settings.subtitle"))
        self.update_url = None

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        holder = QWidget()
        holder.setObjectName("Page")
        body = QVBoxLayout(holder)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(16)
        scroll.setWidget(holder)
        self.layout_.addWidget(scroll, 1)

        for build in (self._appearance_section, self._installing_section, self._data_section,
                      self._about_section, self._credits_section):
            body.addWidget(build())
        body.addStretch()

        back = button(tr("nav.back"), "arrow-left", "secondary")
        back.clicked.connect(window.back_from_settings)
        self.bottom_bar([back])

    # sections ---------------------------------------------------------
    def _appearance_section(self) -> QFrame:
        tr, s, window = self.ctx.tr, self.ctx.settings, self.window_
        frame, lay = section("palette", tr("settings.appearance"))
        seg = QFrame()
        seg.setObjectName("Segmented")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.modes = QButtonGroup(self)
        for i, (mode, icon_name, key) in enumerate((
            ("system", "monitor", "settings.mode_system"),
            ("light", "sun", "settings.mode_light"),
            ("dark", "moon", "settings.mode_dark"),
        )):
            b = button(tr(key), icon_name, "segment")
            b.setCheckable(True)
            b.setProperty("mode", mode)
            b.setChecked(s.get("theme_mode") == mode)
            self.modes.addButton(b, i)
            sl.addWidget(b)
        self.modes.buttonClicked.connect(lambda b: window.set_theme_mode(b.property("mode")))
        row(lay, tr("settings.mode"), seg)
        lay.addWidget(divider())
        self.language = QComboBox()
        for code, name in LANGUAGES.items():
            self.language.addItem(name, code)
        self.language.setCurrentIndex(list(LANGUAGES).index(self.ctx.tr.lang))
        self.language.currentIndexChanged.connect(lambda i: window.change_language(self.language.itemData(i)))
        row(lay, tr("settings.language"), self.language)
        return frame

    def _installing_section(self) -> QFrame:
        tr, s = self.ctx.tr, self.ctx.settings
        frame, lay = section("download", tr("settings.installing"))
        self.backup = Toggle()
        self.backup.setChecked(s.get("backup_chrome"))
        self.backup.toggled.connect(self._backup_changed)
        row(lay, tr("settings.backup"), self.backup)
        self.keep = QComboBox()
        for n in KEEP_CHOICES:
            self.keep.addItem(tr("settings.keep_all") if n == 0 else str(n), n)
        current = s.get("keep_backups")
        self.keep.setCurrentIndex(KEEP_CHOICES.index(current) if current in KEEP_CHOICES else 0)
        self.keep.currentIndexChanged.connect(lambda i: s.set("keep_backups", self.keep.itemData(i)))
        self.keep.setEnabled(self.backup.isChecked())
        row(lay, tr("settings.keep"), self.keep)
        lay.addWidget(divider())
        self.csl = Toggle()
        self.csl.setChecked(s.get("csl_default"))
        self.csl.toggled.connect(lambda on: s.set("csl_default", on))
        row(lay, tr("settings.csl_default"), self.csl, tr("inputs.csl_tip"))
        lay.addWidget(divider())
        self.confirm = Toggle()
        self.confirm.setChecked(s.get("confirm_exit"))
        self.confirm.toggled.connect(lambda on: s.set("confirm_exit", on))
        row(lay, tr("settings.confirm_exit"), self.confirm)
        return frame

    def _data_section(self) -> QFrame:
        ctx, tr = self.ctx, self.ctx.tr
        frame, lay = section("layers", tr("settings.data"))
        self.clear_button = button(tr("settings.clear_cache"), "trash", "danger")
        self.clear_button.clicked.connect(self._clear)
        self.size_label = row(lay, tr("settings.downloads"), self.clear_button, tr("settings.checking"))
        lay.addWidget(divider())
        self.refresh_button = button(tr("settings.refresh_list"), "refresh", "secondary")
        self.refresh_button.clicked.connect(self._refresh_list)
        self.refresh_result = row(lay, tr("settings.theme_list"), self.refresh_button, tr("settings.theme_list_hint"))
        lay.addWidget(divider())
        logs = button(tr("settings.open_logs"), "folder-open", "secondary")
        logs.clicked.connect(lambda: open_folder(ctx.platform.cache_dir))
        log_hint = row(lay, tr("settings.logs"), logs, str(ctx.platform.cache_dir))
        log_hint.setTextInteractionFlags(Qt.TextSelectableByMouse)
        return frame

    def _about_section(self) -> QFrame:
        tr = self.ctx.tr
        frame, lay = section("info", tr("settings.about"))
        top = QHBoxLayout()
        top.setSpacing(14)
        logo = QLabel()
        logo.setPixmap(app_icon(44))
        top.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label(tr("app.title"), "CardTitle"))
        names.addWidget(label(tr("settings.version", version=__version__), "Muted"))
        if self.ctx.platform.portable:
            names.addWidget(label(tr("settings.portable"), "Faint", wrap=True))
        top.addLayout(names, 1)
        lay.addLayout(top)
        self.update_result = label("", "Muted", wrap=True)
        lay.addWidget(self.update_result)
        holder = QWidget()
        buttons = FlowLayout(holder, spacing=8)
        self.update_button = button(tr("settings.check_updates"), "refresh", "primary")
        self.update_button.clicked.connect(self._check_updates)
        self.download_button = button(tr("settings.download_update"), "external", "secondary")
        self.download_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.update_url)))
        self.download_button.hide()
        project = button(tr("settings.project"), "external", "ghost")
        project.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(PROJECT_PAGE)))
        report = button(tr("settings.report"), "alert", "ghost")
        report.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(ISSUES_PAGE)))
        for b in (self.update_button, self.download_button, project, report):
            buttons.addWidget(b)
        lay.addWidget(holder)
        return frame

    def _credits_section(self) -> QFrame:
        tr = self.ctx.tr
        frame, lay = section("heart", tr("settings.credits"))
        for i, (title, text, url) in enumerate((
            ("FirefoxCSS-Store", tr("settings.credit_store"), STORE_SITE),
            ("fx-autoconfig", tr("settings.credit_csl"), FX_AUTOCONFIG_PAGE),
        )):
            if i:
                lay.addWidget(divider())
            visit = button(tr("settings.visit"), "external", "ghost")
            visit.setToolTip(url)
            visit.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            row(lay, title, visit, text)
        return frame

    # ------------------------------------------------------------------
    def enter(self, **_):
        self.ctx.run(run_size, self.ctx.platform, on_done=self._show_size, light=True, owner=self)

    def _show_size(self, size):
        self.size = size
        self.size_label.setText(self.ctx.tr("settings.cache_size", size=human_size(size)))
        self.clear_button.setEnabled(size > 0)

    def _backup_changed(self, on: bool):
        self.ctx.settings.set("backup_chrome", on)
        self.keep.setEnabled(on)

    def _clear(self):
        tr = self.ctx.tr
        if self.ctx.busy:  # a download or an install may be using those files
            info(self.ctx, self, tr("settings.clear_cache"), tr("settings.clear_busy"), "warning")
            return
        dlg = MessageDialog(self.ctx, self, tr("settings.clear_cache"),
                            tr("settings.clear_confirm", size=human_size(getattr(self, "size", 0))), "error",
                            buttons=[(False, tr("dialog.no"), "secondary"), (True, tr("dialog.yes"), "danger")])
        dlg.exec()
        if dlg.choice is not True:
            return
        self.clear_button.setEnabled(False)
        # the home page may point at files that are about to go
        self.window_.pages["home"].clear()
        self.ctx.run(run_clear, self.ctx.platform, on_done=lambda _n: self._show_size(0), owner=self)

    def _refresh_list(self):
        self.refresh_button.setEnabled(False)
        self.refresh_result.setText(self.ctx.tr("settings.checking"))

        def done(catalog):
            self.ctx.catalog = catalog
            self.refresh_button.setEnabled(True)
            self.refresh_result.setText(self.ctx.tr("settings.refreshed", count=len(catalog.themes)))

        def failed(error):
            self.refresh_button.setEnabled(True)
            self.refresh_result.setText(f"{self.ctx.tr('picker.no_themes')} ({error})")
            self.refresh_result.setStyleSheet(f"color: {style.T.DANGER};")

        self.ctx.run(load_fresh_catalog, self.ctx.platform.catalog_file, on_done=done, on_error=failed, light=True, owner=self)

    def _check_updates(self):
        tr = self.ctx.tr
        self.update_button.setEnabled(False)
        self.update_result.setText(tr("settings.checking"))
        self.update_result.setStyleSheet("")

        def done(result):
            self.update_button.setEnabled(True)
            if result.newer:
                self.update_url = result.url
                self.update_result.setText(tr("settings.update_available", version=result.latest))
                self.update_result.setStyleSheet(f"color: {style.T.SUCCESS}; font-weight: 600;")
                self.download_button.show()
            else:
                self.update_result.setText(tr("settings.up_to_date", version=__version__))

        def failed(error):
            self.update_button.setEnabled(True)
            self.update_result.setText(tr("settings.update_failed"))
            self.update_result.setToolTip(error)
            self.update_result.setStyleSheet(f"color: {style.T.DANGER};")

        self.ctx.run(run_update_check, on_done=done, on_error=failed, light=True, owner=self)
