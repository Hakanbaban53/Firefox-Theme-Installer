"""Main window: wires the pages together, plus the app start-up (run)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QWidget

from .. import APP_NAME, ASSETS_DIR, __version__
from ..core.cache import remove_old_runtimes
from ..core.i18n import LANGUAGES, Translator
from ..core.logs import setup_logging
from ..core.platform import get_platform, portable_dir
from ..core.settings import Settings
from . import icons
from .appearance import apply_appearance, set_qt_language
from .context import AppContext
from .pages.home import HomePage
from .pages.install import InstallPage, RemovePage
from .pages.settings import SettingsPage
from .pages.status import StatusPage
from .shell import PAGE_ORDER, Sidebar, SlidingStack
from .widgets import confirm_exit

COMPACT_BELOW = 1000  # window width under which the side panel shrinks to icons


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._force_quit = False
        self._before_settings = "home"
        self.setWindowIcon(QIcon(str(ASSETS_DIR / "app-icon.svg")))
        self.setMinimumSize(720, 560)  # smaller windows get the compact side panel
        size = ctx.settings.get("window_size")
        if isinstance(size, list) and len(size) == 2 and all(isinstance(v, int) for v in size):
            self.resize(max(size[0], 1080), max(size[1], 700))
        else:
            self.resize(1120, 720)
        self.setAcceptDrops(True)  # drop a theme zip to import it
        self.build()
        app = QApplication.instance()
        try:  # follow the OS when it switches between light and dark
            app.styleHints().colorSchemeChanged.connect(self._system_scheme_changed)
        except AttributeError:
            pass

    def build(self):
        self.setWindowTitle(self.ctx.tr("app.title"))
        root = QWidget()
        root.setObjectName("Content")
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.sidebar = Sidebar(self.ctx, self.open_settings)
        self.sidebar.set_compact(self.width() < COMPACT_BELOW)  # rebuilt after a language change
        lay.addWidget(self.sidebar)
        self.stack = SlidingStack()
        self.pages = {
            "home": HomePage(self.ctx, self),
            "install": InstallPage(self.ctx, self),
            "remove": RemovePage(self.ctx, self),
            "status": StatusPage(self.ctx, self),
            "settings": SettingsPage(self.ctx, self),
        }
        for name in PAGE_ORDER:
            self.stack.addWidget(self.pages[name])
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.language = self.pages["settings"].language

    def current_page(self) -> str:
        return PAGE_ORDER[self.stack.target()]

    # rebuilding (language / light-dark) ------------------------------------
    def rebuild(self, page: str = "home"):
        """Build the window again with the current language and colors,
        keeping the theme you picked and its downloaded files."""
        picked = self.pages["home"].state()
        before = self._before_settings
        old = self.centralWidget()
        self.build()
        old.deleteLater()
        self.pages["home"].restore(*picked)
        self._before_settings = before
        self.stack.setCurrentIndex(PAGE_ORDER.index(page))
        self.pages[page].enter()
        self._sync_sidebar(page)

    def change_language(self, code: str):
        if self.ctx.busy or code == self.ctx.tr.lang:  # don't rebuild under a running task
            self.language.blockSignals(True)
            self.language.setCurrentIndex(list(LANGUAGES).index(self.ctx.tr.lang))
            self.language.blockSignals(False)
            return
        self.ctx.settings.set_language(code)
        self.ctx.tr = Translator(code)  # applied right away; the old app needed a restart
        set_qt_language(QApplication.instance(), code)
        self.rebuild(self.current_page())
        self.language.setFocus()

    def set_theme_mode(self, mode: str):
        self.ctx.settings.set("theme_mode", mode)
        if self.ctx.busy:
            return  # saved; applied the next time the window is built
        apply_appearance(QApplication.instance(), mode)
        icons._pixmap.cache_clear()
        self.rebuild(self.current_page())

    def _system_scheme_changed(self, *_):
        if self.ctx.settings.get("theme_mode") == "system" and not self.ctx.busy:
            self.set_theme_mode("system")

    # navigation --------------------------------------------------------------
    def show_page(self, name: str, **params):
        page = self.pages[name]
        page.enter(**params)
        if name != "settings":
            self._before_settings = name if name != "status" else self._before_settings
        self._sync_sidebar(name)
        self.stack.slide_to(PAGE_ORDER.index(name))

    def _sync_sidebar(self, name: str):
        step = self.pages[name].step
        if step is not None:
            self.sidebar.steps.set_step(step)
        self.sidebar.settings_button.setChecked(name == "settings")

    def open_settings(self):
        if self.current_page() == "settings":
            self.back_from_settings()
        else:
            if self.current_page() != "status":
                self._before_settings = self.current_page()
            self.show_page("settings")

    def back_from_settings(self):
        self.show_page(self._before_settings or "home")

    # drag and drop ------------------------------------------------------------
    @staticmethod
    def _dropped_zip(event):
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        if len(urls) == 1 and urls[0].isLocalFile() and urls[0].toLocalFile().lower().endswith(".zip"):
            return urls[0].toLocalFile()
        return None

    def dragEnterEvent(self, event):
        if self._dropped_zip(event) and not self.ctx.busy:
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = self._dropped_zip(event)
        if path and not self.ctx.busy:
            event.acceptProposedAction()
            self.show_page("home")
            self.pages["home"].import_file(path)

    # closing ------------------------------------------------------------------
    def quit_without_asking(self):
        self._force_quit = True
        self.close()

    def resizeEvent(self, event):  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self.sidebar.set_compact(event.size().width() < COMPACT_BELOW)

    def closeEvent(self, event):
        ask = self.ctx.busy or self.ctx.settings.get("confirm_exit")
        if self._force_quit or not ask or confirm_exit(self.ctx, self):
            if self.ctx.preview is not None:
                self.ctx.preview.stop()  # the preview Firefox goes with the app; the user's own stays
            if not self.isMaximized():
                self.ctx.settings.set("window_size", [self.width(), self.height()])
            event.accept()
        else:
            event.ignore()


def built_app_folder() -> Path | None:
    """Where the user keeps the built app: the folder holding the single-file
    program (not the cache it unpacks to), or the .app bundle on macOS.
    None when running from source or a pip install."""
    compiled = globals().get("__compiled__")  # set by Nuitka in compiled modules
    if compiled is None or not getattr(compiled, "standalone", False):
        return None
    return Path(compiled.containing_dir)


def unpacked_runtime() -> Path | None:
    """Folder the single-file build unpacked itself to, or None."""
    compiled = globals().get("__compiled__")
    if compiled is None or not getattr(compiled, "onefile", False):
        return None
    return Path(sys.executable).parent


def build_context() -> AppContext:
    platform = get_platform(data_dir=portable_dir(os.environ, built_app_folder()))
    setup_logging(platform.cache_dir, __version__)
    settings = Settings(platform.settings_file)
    return AppContext(platform=platform, settings=settings, tr=Translator(settings.language()))


def run(argv=None, import_path: str | None = None, smoke_test: bool = False) -> int:
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("firefox-theme-installer")
    app.setStyle("Fusion")  # same look on every OS
    ctx = build_context()
    apply_appearance(app, ctx.settings.get("theme_mode"))
    set_qt_language(app, ctx.tr.lang)
    window = MainWindow(ctx)
    window.show()
    runtime = unpacked_runtime()
    if runtime is not None:  # tidy up what older versions unpacked
        ctx.run(lambda report: remove_old_runtimes(runtime), light=True)
    if import_path:  # "Open with" on a theme zip, or a path on the command line
        QTimer.singleShot(0, lambda: window.pages["home"].import_file(import_path))
    if smoke_test:  # CI: the built binary starts, draws its window and quits cleanly
        QTimer.singleShot(1500, window.quit_without_asking)
    return app.exec()
