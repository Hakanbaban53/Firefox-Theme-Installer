"""Light, dark or system look, and round popup corners."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QLibraryInfo, QObject, Qt, QTranslator
from PySide6.QtWidgets import QAbstractItemView, QApplication, QComboBox, QMenu, QStyledItemDelegate, QWidget

from .. import ASSETS_DIR, PACKAGE_DIR
from . import style
from .style import palette, stylesheet

_qt_translator: QTranslator | None = None
QT_TRANSLATIONS_DIR = "qt-translations"  # tools/build.py copies qtbase_<lang>.qm here


def set_qt_language(app, lang: str) -> bool:
    """Translate Qt's own texts (text field menus, file dialogs) to the app language."""
    global _qt_translator
    if _qt_translator is not None:
        app.removeTranslator(_qt_translator)
        _qt_translator = None
    if lang == "en":
        return True
    translator = QTranslator(app)
    # Qt's own folder when running from source or a pip install; the built app
    # carries just the files for its languages next to its other data.
    for folder in (QLibraryInfo.path(QLibraryInfo.TranslationsPath), str(PACKAGE_DIR / QT_TRANSLATIONS_DIR)):
        if translator.load(f"qtbase_{lang}", folder):
            app.installTranslator(translator)
            _qt_translator = translator
            return True
    return False


def resolve_mode(mode: str) -> str:
    """'system' -> 'dark' or 'light' from the OS setting (Qt 6.5+), falling
    back to the brightness of the system palette, then to dark."""
    if mode in ("dark", "light"):
        return mode
    app = QApplication.instance()
    if app is not None:
        try:
            scheme = app.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
            if scheme == Qt.ColorScheme.Light:
                return "light"
        except AttributeError:
            pass
    return "dark"


class RoundPopups(QObject):
    """Give menus and drop-down lists real rounded corners.

    A popup is its own window, and the style sheet's border-radius only rounds
    what is painted inside it: the window's square corners stayed visible
    around the curve. A see-through window background (and no square drop
    shadow) leaves only the rounded part."""

    def eventFilter(self, obj, event):  # noqa: N802 (Qt name)
        if event.type() == QEvent.Polish:
            if isinstance(obj, QMenu):
                self.make_round(obj)
            elif isinstance(obj, QComboBox):
                container = obj.view().window()
                self.make_round(container)
                # the list holds the rounded background; its holder paints nothing
                # (only a style sheet set on the holder itself reaches it)
                container.setStyleSheet("QComboBoxPrivateContainer { background: transparent; border: none; }")
                # Qt's default combo delegate ignores ::item style rules and draws a
                # dotted focus box; the styled delegate follows the style sheet.
                if not isinstance(obj.itemDelegate(), QStyledItemDelegate):
                    obj.setItemDelegate(QStyledItemDelegate(obj))
        elif event.type() == QEvent.Show and obj.metaObject().className() == "QComboBoxPrivateContainer":
            # rows were placed before the style sheet's ::item padding applied
            view = obj.findChild(QAbstractItemView)
            if view is not None:
                view.doItemsLayout()
        return False

    @staticmethod
    def make_round(popup: QWidget) -> None:
        if popup.testAttribute(Qt.WA_TranslucentBackground) or popup.testAttribute(Qt.WA_WState_Created):
            return  # done already, or too late: the native window exists
        popup.setAttribute(Qt.WA_TranslucentBackground)
        popup.setWindowFlags(popup.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)


_round_popups = RoundPopups()


def apply_appearance(app, mode: str) -> None:
    app.removeEventFilter(_round_popups)
    app.installEventFilter(_round_popups)
    style.set_mode(resolve_mode(mode))
    app.setPalette(palette())
    app.setStyleSheet(stylesheet(ASSETS_DIR))
