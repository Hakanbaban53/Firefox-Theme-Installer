from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...core.backups import backup_folders
from ...core.catalog import Theme
from ...core.downloader import ThemeFiles
from ...core.installer import detect_installed_theme
from ...core.platform import find_app_dir, find_firefox_executable
from ...core.preview import PreviewSession
from ...core.profiles import all_profiles, find_default_profile, profile_in_use
from .. import icons, style
from ..actions import export_installed, open_folder
from ..dialogs.backups import BackupsDialog
from ..dialogs.theme_detail import ThemeDetailDialog
from ..widgets import FolderInputs, Toggle, button, card, icon_color, icon_tile, info, label, notice
from . import Page


def info_card(icon_name: str, eyebrow: str):
    """Card with an icon tile, a small caption, a main text and room for a button."""
    frame, lay = card(margins=(18, 16, 18, 16), vertical=False, spacing=14)
    lay.addWidget(icon_tile(icon_name, 44, gradient=False), 0, Qt.AlignTop)
    col = QVBoxLayout()
    col.setSpacing(4)
    col.addWidget(label(eyebrow, "Eyebrow"))
    text = label("", "CardTitle", wrap=True)
    col.addWidget(text)
    lay.addLayout(col, 1)
    return frame, lay, text


class InstalledThemeCard(QWidget):
    """'Current theme: X' plus a details button."""

    def __init__(self, ctx, parent_page):
        super().__init__()
        self.ctx = ctx
        self.page = parent_page
        self.theme: Theme | None = None
        frame, lay, self.label = info_card("layers", ctx.tr.caps("installed.title"))
        self.profile = None
        self.details = button(ctx.tr("installed.details"), "info", "secondary")
        self.details.clicked.connect(lambda: ThemeDetailDialog(ctx, self.theme, self.page).exec())
        self.details.hide()
        self.folder = button("", "folder-open", "icon", ctx.tr("installed.open_folder"))
        self.folder.clicked.connect(lambda: open_folder(self.profile / "chrome"))
        self.export = button("", "upload", "icon", ctx.tr("export.tip"))
        self.export.clicked.connect(lambda: export_installed(ctx, self.page, self.profile))
        self.backups = button("", "history", "secondary", ctx.tr("backups.open_tip"))
        self.backups.clicked.connect(self.open_backups)
        for b in (self.details, self.backups, self.folder, self.export):
            lay.addWidget(b, 0, Qt.AlignVCenter)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)

    def refresh(self, profile):
        tr = self.ctx.tr
        state = detect_installed_theme(profile if profile and profile.is_dir() else None)
        self.theme = state.theme
        self.profile = profile
        self.folder.setVisible(state.state != "none")
        self.export.setVisible(state.state != "none")
        count = len(backup_folders(profile)) if profile else 0
        self.backups.setText("\u2002" + tr("backups.button", count=count))
        self.backups.setVisible(bool(profile and profile.is_dir()) and (count > 0 or state.state != "none"))
        if state.state == "known":
            self.label.setText(state.theme.title)
            self.details.show()
        else:
            self.label.setText(tr("installed.unknown" if state.state == "unknown" else "installed.none"))
            self.details.hide()


    def open_backups(self):
        if self.profile:
            BackupsDialog(self.ctx, self.profile, self.page, on_change=self.page.profile_changed).exec()


class FolderPage(Page):
    """Shared by the install and remove pages."""

    step = 1
    header_key = ""
    with_csl = False

    def __init__(self, ctx, window):
        prefix = self.header_key.split(".")[0]
        super().__init__(ctx, window, ctx.tr(self.header_key), ctx.tr(f"{prefix}.subtitle"))
        platform = ctx.platform
        self.inputs = FolderInputs(ctx, find_default_profile(platform), find_app_dir(platform), self.with_csl,
                                   profiles=all_profiles(platform))
        self.layout_.addWidget(self.inputs)
        # Firefox reads the theme when it starts; say so when it's open
        self.firefox_open = notice(ctx.tr("firefox_open.restart"))
        self.firefox_open.hide()
        self.layout_.addWidget(self.firefox_open)
        self.installed = InstalledThemeCard(ctx, self)
        self.middle = QVBoxLayout()
        self.middle.setSpacing(12)
        self.middle.addWidget(self.installed, 1)
        self.layout_.addLayout(self.middle)
        self.inputs.changed.connect(self._inputs_changed)

    def _inputs_changed(self):
        self.profile_changed()

    def profile_changed(self):
        """The profile field changed, or something changed in the profile."""
        profile = self.inputs.profile()
        self.installed.refresh(profile)
        self.firefox_open.setVisible(bool(profile) and profile_in_use(profile))
        self.update_buttons()

    def update_buttons(self):
        pass

    def back_button(self):
        b = button(self.ctx.tr("nav.back"), "arrow-left", "secondary")
        b.clicked.connect(lambda: self.window_.show_page("home"))
        return b


class InstallPage(FolderPage):
    header_key = "install.header"
    with_csl = True

    def __init__(self, ctx, window):
        super().__init__(ctx, window)
        tr = ctx.tr
        self.theme: Theme | None = None
        self.files: ThemeFiles | None = None

        frame, lay, self.preview_text = info_card("eye", tr.caps("install.preview_label"))
        self.preview_button = button(tr("install.preview_button"), "eye", "secondary")
        self.preview_button.clicked.connect(self._preview_clicked)
        lay.addWidget(self.preview_button, 0, Qt.AlignVCenter)
        self.middle.addWidget(frame, 1)
        if self.inputs.csl_box is not None and ctx.settings.get("csl_default"):
            self.inputs.csl_box.setChecked(True)
        self.layout_.addStretch()

        self.install_button = button(tr("nav.install"), "download", "primary")
        self.install_button.clicked.connect(self.install)
        self.bottom_bar([self.exit_button(), self.back_button(), self.install_button])
        self._inputs_changed()

    def enter(self, theme: Theme | None = None, files: ThemeFiles | None = None, **_):
        if theme is not None:
            self.theme, self.files = theme, files
        self.preview_text.setText(self.theme.title if self.theme else "")
        self._inputs_changed()

    def update_buttons(self):
        if not hasattr(self, "install_button"):
            return
        previewing = self.ctx.preview is not None
        tr = self.ctx.tr
        # The preview may have copied script-loader files into the Firefox
        # folder that it removes when it closes, so no install meanwhile.
        self.install_button.setEnabled(self.inputs.valid and self.files is not None and not previewing)
        self.preview_button.setText("\u2002" + tr("install.close_preview" if previewing else "install.preview_button"))
        self.preview_button.setIcon(icons.icon("x" if previewing else "eye", icon_color("secondary"), 18, style.T.FAINT))
        self.preview_button.setEnabled(previewing or self.files is not None)

    def _preview_clicked(self):
        if self.ctx.preview is not None:
            self.ctx.preview.stop()  # closes only the preview's own Firefox
            self.preview_button.setEnabled(False)
        else:
            self.preview()

    def install(self):
        self.window_.show_page(
            "status", mode="install", theme=self.theme, files=self.files,
            profile=self.inputs.profile(), app_dir=self.inputs.app_dir(),
            use_csl=self.inputs.use_csl(),
        )

    def preview(self):
        tr = self.ctx.tr
        platform = self.ctx.platform
        app_dir = self.inputs.app_dir()
        session = PreviewSession(
            preview_dir=platform.preview_dir,
            theme_dir=self.files.chrome_dir,
            firefox=find_firefox_executable(platform, app_dir),
            os_key=platform.key,
            theme_user_js=self.files.user_js,
            app_dir=app_dir,
            autoconfig_dir=platform.autoconfig_dir,
            use_script_loader=self.inputs.use_csl(),
        )
        self.ctx.preview = session
        self.update_buttons()
        ctx, window = self.ctx, self.window_

        def run(report):
            return session.run(log=lambda line: report(line))

        def finished(*_):
            if ctx.preview is session:
                ctx.preview = None
            # the page may have been rebuilt (language or look changed) meanwhile
            window.pages["install"].update_buttons()

        def failed(error):
            finished()
            info(ctx, window, tr("install.preview_label"), tr("install.preview_failed", error=error), "error")

        # light: an open preview doesn't block switching the language or the look
        ctx.run(run, on_done=finished, on_error=failed, light=True)


class RemovePage(FolderPage):
    header_key = "remove.header"

    def __init__(self, ctx, window):
        super().__init__(ctx, window)
        tr = ctx.tr
        frame, lay, text = info_card("code", tr.caps("inputs.csl_name"))
        text.hide()
        self.csl_remove = Toggle(tr("remove.keep_csl"))
        self.csl_remove.setChecked(True)
        lay.itemAt(1).layout().addWidget(self.csl_remove)
        # the removed theme can be put back from Backups
        self.keep_backup = Toggle(tr("remove.keep_backup"))
        self.keep_backup.setChecked(ctx.settings.get("backup_chrome"))
        lay.itemAt(1).layout().addWidget(self.keep_backup)
        self.middle.addWidget(frame, 1)
        self.layout_.addStretch()

        self.remove_button = button(tr("nav.remove"), "trash", "danger")
        self.remove_button.clicked.connect(self.remove)
        self.bottom_bar([self.exit_button(), self.back_button(), self.remove_button])
        self._inputs_changed()

    def enter(self, **_):
        self._inputs_changed()

    def update_buttons(self):
        if hasattr(self, "remove_button"):
            self.remove_button.setEnabled(self.inputs.valid)

    def remove(self):
        self.window_.show_page(
            "status", mode="remove", profile=self.inputs.profile(),
            app_dir=self.inputs.app_dir(), remove_csl=self.csl_remove.isChecked(),
            keep_backup=self.keep_backup.isChecked(),
        )
