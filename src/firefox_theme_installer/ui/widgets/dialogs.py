"""The rounded message dialog and its shortcuts (exit, info)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import icons, style
from ..context import AppContext
from .basics import button, label


# dialogs -------------------------------------------------------------------
class MessageDialog(QDialog):
    """Small rounded dialog with an icon, used for exit and done messages."""

    def __init__(self, ctx: AppContext, parent, title: str, text: str, kind: str = "info", buttons=()):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.choice = None
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 24, 26, 20)
        lay.setSpacing(14)
        top = QHBoxLayout()
        top.setSpacing(14)
        color, ic = {"info": (style.T.SUCCESS, "check-circle"), "question": (style.ORANGE, "power"),
                     "warning": (style.T.WARNING, "alert"), "error": (style.T.DANGER, "alert")}[kind]
        badge = QLabel()
        badge.setPixmap(icons.pixmap(ic, color, 34))
        badge.setAlignment(Qt.AlignTop)
        top.addWidget(badge)
        texts = QVBoxLayout()
        texts.addWidget(label(title, "CardTitle"))
        texts.addWidget(label(text, "Muted", wrap=True))
        top.addLayout(texts, 1)
        lay.addLayout(top)
        row = QHBoxLayout()
        row.addStretch()
        for value, text_, kind_ in buttons:
            b = button(text_, kind=kind_)
            b.clicked.connect(lambda _=False, v=value: self._choose(v))
            row.addWidget(b)
            if kind_ == "primary":
                b.setDefault(True)
        lay.addLayout(row)

    def _choose(self, value):
        self.choice = value
        self.accept()


def confirm_exit(ctx: AppContext, parent: QWidget) -> bool:
    tr = ctx.tr
    dlg = MessageDialog(
        ctx, parent, tr("dialog.exit_title"),
        tr("dialog.busy_text") if ctx.busy else tr("dialog.exit_text"), "question",
        buttons=[(False, tr("dialog.no"), "secondary"), (True, tr("dialog.yes"), "danger")],
    )
    dlg.exec()
    return dlg.choice is True


def info(ctx: AppContext, parent: QWidget, title: str, text: str, kind: str = "info") -> None:
    MessageDialog(ctx, parent, title, text, kind, buttons=[(True, ctx.tr("dialog.ok"), "primary")]).exec()
