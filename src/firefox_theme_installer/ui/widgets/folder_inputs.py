"""Profile and program folder fields with their checks."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import icons, style
from ..context import AppContext
from .basics import button, card, divider, icon_tile, label
from .controls import Toggle


# folder inputs ---------------------------------------------------------------
class FolderInputs(QWidget):
    """Profile and application folder fields, the 'Edit Inputs' switch and
    (optionally) the Custom Script Loader switch.

    An empty field means "use the detected folder", shown as the placeholder.
    The program folder only has to exist when the Custom Script Loader is on,
    since nothing else is written there.
    """

    changed = Signal()

    def __init__(self, ctx: AppContext, profile: Path | None, app_dir: Path | None, with_csl: bool,
                 profiles=()):
        super().__init__()
        tr = ctx.tr
        self.ctx = ctx
        self.valid = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        frame, lay = card(spacing=14)
        self.profile_edit, self.profile_browse, self.profile_state = self._row(
            lay, "folder", tr("inputs.profile_folder"), str(profile or ""), profiles)
        lay.addWidget(divider())
        self.app_edit, self.app_browse, self.app_state = self._row(
            lay, "monitor", tr("inputs.application_folder"), str(app_dir or ""))
        lay.addWidget(divider())

        switches = QHBoxLayout()
        switches.setSpacing(28)
        self.edit_box = Toggle(tr("inputs.edit"))
        switches.addWidget(self.edit_box)
        self.csl_box = None
        if with_csl:
            self.csl_box = Toggle(tr("inputs.csl"))
            self.csl_box.setToolTip(tr("inputs.csl_tip"))
            self.csl_box.toggled.connect(self.validate)
            switches.addWidget(self.csl_box)
            tip = QLabel()
            tip.setPixmap(icons.pixmap("info", style.T.MUTED, 16))
            tip.setToolTip(tr("inputs.csl_tip"))
            switches.addWidget(tip)
        switches.addStretch()
        lay.addLayout(switches)
        outer.addWidget(frame)

        self.banner = QFrame()
        self.banner.setObjectName("Banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(12, 8, 12, 8)
        bi = QLabel()
        bi.setPixmap(icons.pixmap("alert", style.T.DANGER, 18))
        bl.addWidget(bi, 0, Qt.AlignTop)
        self.invalid = label("", wrap=True)
        bl.addWidget(self.invalid, 1)
        self.banner.hide()
        outer.addWidget(self.banner)

        self.edit_box.toggled.connect(self._set_editable)
        for edit in (self.profile_edit, self.app_edit):
            edit.textChanged.connect(self.validate)
        self._set_editable(False)
        self.validate()

    def _row(self, lay, icon_name: str, title: str, placeholder: str, profiles=()):
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addWidget(icon_tile(icon_name, 40, gradient=False))
        col = QVBoxLayout()
        col.setSpacing(6)
        col.addWidget(label(title, "Eyebrow"))
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.setToolTip(placeholder)
        edit.setAccessibleName(title)
        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(edit, 1)
        state = QLabel()
        state.setFixedSize(18, 18)
        line.addWidget(state)
        if len(profiles) > 1:
            line.addWidget(self._profile_menu(edit, profiles))
        browse = button("", "folder-open", "icon", self.ctx.tr("inputs.browse"))
        browse.setAccessibleName(self.ctx.tr("inputs.browse"))

        def pick():
            start = edit.text() or edit.placeholderText() or str(Path.home())
            folder = QFileDialog.getExistingDirectory(self, self.ctx.tr("inputs.browse"), start)
            if folder:
                edit.setText(folder)
        browse.clicked.connect(pick)
        line.addWidget(browse)
        col.addLayout(line)
        row.addLayout(col, 1)
        lay.addLayout(row)
        return edit, browse, state

    def _profile_menu(self, edit: QLineEdit, profiles) -> QPushButton:
        """A button listing every profile in profiles.ini. Picking one fills
        the field and turns on Edit Inputs, so other profiles are one click
        away instead of a folder hunt."""
        tr = self.ctx.tr
        b = button("", "user", "icon", tr("inputs.profiles"))
        b.setAccessibleName(tr("inputs.profiles"))
        menu = QMenu(b)
        for prof in profiles:
            text = f"{prof.name}  ({tr('inputs.default')})" if prof.is_default else prof.name
            action = menu.addAction(text)
            action.setToolTip(str(prof.path))
            action.triggered.connect(lambda _=False, p=prof.path: self._use_profile(edit, p))
        menu.setToolTipsVisible(True)
        b.setMenu(menu)
        b.setStyleSheet("QPushButton::menu-indicator { image: none; width: 0; }")
        return b

    def _use_profile(self, edit: QLineEdit, path: Path):
        self.edit_box.setChecked(True)
        edit.setText(str(path))

    def _set_editable(self, on: bool):
        for w in (self.profile_edit, self.app_edit, self.profile_browse, self.app_browse):
            w.setEnabled(on)

    def profile(self) -> Path | None:
        text = self.profile_edit.text().strip() or self.profile_edit.placeholderText()
        return Path(text).expanduser() if text else None

    def app_dir(self) -> Path | None:
        text = self.app_edit.text().strip() or self.app_edit.placeholderText()
        return Path(text).expanduser() if text else None

    def use_csl(self) -> bool:
        return bool(self.csl_box and self.csl_box.isChecked())

    def _mark(self, edit: QLineEdit, state_label: QLabel, ok: bool | None):
        edit.setProperty("state", "" if ok is None else ("valid" if ok else "invalid"))
        edit.style().unpolish(edit)
        edit.style().polish(edit)
        if ok is None:
            state_label.clear()
        else:
            state_label.setPixmap(icons.pixmap("check-circle" if ok else "alert", style.T.SUCCESS if ok else style.T.DANGER, 18))

    def validate(self, *_) -> bool:
        tr = self.ctx.tr
        problems = []
        profile = self.profile()
        profile_ok = bool(profile and profile.is_dir())
        self._mark(self.profile_edit, self.profile_state, profile_ok)
        if not profile_ok:
            problems.append(tr("inputs.profile_missing") if not self.profile_edit.text().strip()
                            else tr("inputs.not_found", name=tr("inputs.profile_folder")))

        app = self.app_dir()
        app_ok = bool(app and app.is_dir())
        if self.app_edit.text().strip() or self.use_csl():
            self._mark(self.app_edit, self.app_state, app_ok)
            if not app_ok:
                problems.append(tr("inputs.app_missing") if self.use_csl()
                                else tr("inputs.not_found", name=tr("inputs.application_folder")))
        else:
            self._mark(self.app_edit, self.app_state, None)

        self.invalid.setText("\n".join(problems))
        self.banner.setVisible(bool(problems))
        self.valid = not problems
        self.changed.emit()
        return self.valid
