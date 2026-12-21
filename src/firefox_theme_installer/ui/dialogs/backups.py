"""Backups of a profile's chrome folder: put one back, keep, open or delete it."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QDateTime, QLocale, Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ...core.backups import (
    Backup,
    build_backup_plan,
    build_delete_plan,
    build_restore_plan,
    folder_size,
    list_backups,
    set_pinned,
)
from ...core.cache import human_size
from ...core.fileops import Executor
from ...core.profiles import profile_in_use
from .. import icons, style
from ..actions import open_folder
from ..context import AppContext
from ..widgets import MessageDialog, StateLine, button, icon_tile, info, label, notice


def run_plan(os_key, factory, report):
    """Worker: build the plan (it reads the profile) and run it."""
    result = Executor(os_key).run(factory())
    if not result.ok:
        raise RuntimeError("; ".join(result.errors) or "failed")
    return result


def read_rows(profile: Path, report):
    """Worker: the backups with their sizes (reads every file, so not on the UI thread)."""
    return [(b, folder_size(b.path)) for b in list_backups(profile)]


class BackupsDialog(QDialog):
    """Every chrome.backup-* folder of one profile, newest first.

    on_change is called after anything changed in the profile, so the page
    behind can show the theme that is in use now."""

    def __init__(self, ctx: AppContext, profile: Path, parent=None, on_change=None):
        super().__init__(parent)
        tr = ctx.tr
        self.ctx = ctx
        self.profile = Path(profile)
        self.on_change = on_change
        self.setWindowTitle(tr("backups.title"))
        self.setModal(True)
        self.setMinimumSize(520, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 22, 22, 18)
        lay.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(icon_tile("history", 44))
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label(tr("backups.title"), "CardTitle"))
        hint = label(tr("backups.hint", profile=self.profile.name), "Muted", wrap=True)
        hint.setToolTip(str(self.profile))
        col.addWidget(hint)
        head.addLayout(col, 1)
        lay.addLayout(head)

        self.notice = notice(tr("firefox_open.restart"))
        lay.addWidget(self.notice)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # rows wrap their text instead
        holder = QWidget()
        holder.setObjectName("Page")
        self.rows = QVBoxLayout(holder)
        self.rows.setContentsMargins(0, 0, 6, 0)
        self.rows.setSpacing(8)
        scroll.setWidget(holder)
        lay.addWidget(scroll, 1)

        self.state = StateLine()
        self.state.hide()
        lay.addWidget(self.state)

        bar = QHBoxLayout()
        self.backup_now = button(tr("backups.backup_now"), "history", "secondary", tr("backups.backup_now_tip"))
        self.backup_now.clicked.connect(self._backup_now)
        bar.addWidget(self.backup_now)
        bar.addStretch()
        close = button(tr("dialog.close"), kind="primary")
        close.clicked.connect(self.accept)
        bar.addWidget(close)
        lay.addLayout(bar)

        self.resize(640, 520)
        self.refresh()

    # list ----------------------------------------------------------------
    def refresh(self):
        self.notice.setVisible(profile_in_use(self.profile))
        self.backup_now.setEnabled((self.profile / "chrome").is_dir())
        self._clear_rows()
        self.rows.addWidget(label(self.ctx.tr("backups.loading"), "Faint"))
        self.ctx.run(read_rows, self.profile, on_done=self._show_rows, light=True, owner=self)

    def _clear_rows(self):
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _show_rows(self, rows):
        self._clear_rows()
        if not rows:
            empty = label(self.ctx.tr("backups.empty"), "Muted", wrap=True)
            empty.setAlignment(Qt.AlignCenter)
            self.rows.addWidget(empty)
        for backup, size in rows:
            self.rows.addWidget(self._row(backup, size))
        self.rows.addStretch()

    def date_text(self, backup: Backup) -> str:
        if backup.created is None:
            return backup.name
        d = backup.created
        when = QDateTime(d.year, d.month, d.day, d.hour, d.minute, d.second)
        return QLocale(self.ctx.tr.lang).toString(when, QLocale.ShortFormat)

    def _row(self, backup: Backup, size: int) -> QFrame:
        tr = self.ctx.tr
        frame = QFrame()
        frame.setObjectName("BackupRow")
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(14, 10, 10, 10)
        lay.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(2)
        if backup.theme is not None:
            title = backup.theme.title
        else:
            title = tr("backups.unknown_theme" if backup.has_css else "backups.no_theme")
        col.addWidget(label(title, "CardTitle", wrap=True))
        facts = f"{self.date_text(backup)}  ·  {human_size(size)}"
        if backup.pinned:
            facts += f"  ·  {tr('backups.kept')}"
        sub = label(facts, "Faint", wrap=True)
        sub.setToolTip(str(backup.path))
        col.addWidget(sub)
        lay.addLayout(col, 1)

        restore = button(tr("backups.restore"), "undo", "secondary", tr("backups.restore_tip"))
        restore.clicked.connect(lambda: self._restore(backup))
        restore.setEnabled(backup.has_css)
        pin = button("", "pin", "icon", tr("backups.unpin" if backup.pinned else "backups.pin"))
        if backup.pinned:
            pin.setIcon(icons.icon("pin", style.T.WARNING, 18))
        pin.clicked.connect(lambda: self._pin(backup))
        folder = button("", "folder-open", "icon", tr("installed.open_folder"))
        folder.clicked.connect(lambda: open_folder(backup.path))
        delete = button("", "trash", "icon", tr("backups.delete"))
        delete.setIcon(icons.icon("trash", style.T.DANGER, 18))
        delete.clicked.connect(lambda: self._delete(backup))
        for b in (restore, pin, folder, delete):
            lay.addWidget(b, 0, Qt.AlignVCenter)
        return frame

    # actions -------------------------------------------------------------
    def _ask(self, title: str, text: str, yes: str, kind: str) -> bool:
        tr = self.ctx.tr
        dlg = MessageDialog(self.ctx, self, title, text, "error" if kind == "danger" else "warning",
                            buttons=[(False, tr("backups.cancel"), "secondary"), (True, yes, kind)])
        dlg.exec()
        return dlg.choice is True

    def _restore(self, backup: Backup):
        tr = self.ctx.tr
        name = backup.theme.title if backup.theme else tr("backups.unknown_theme")
        installed = (self.profile / "chrome").exists()
        text = tr("backups.restore_confirm", theme=name, date=self.date_text(backup))
        if installed:
            text += "\n\n" + tr("backups.restore_keeps")
        if not self._ask(tr("backups.restore"), text, tr("backups.restore"), "primary"):
            return
        profile = self.profile
        self._work(tr("backups.restoring"), lambda: build_restore_plan(profile, backup.path),
                   tr("backups.restored", theme=name))

    def _backup_now(self):
        tr = self.ctx.tr
        profile, keep = self.profile, self.ctx.settings.get("keep_backups")
        self._work(tr("backups.saving"), lambda: build_backup_plan(profile, keep=keep), tr("backups.saved"))

    def _delete(self, backup: Backup):
        tr = self.ctx.tr
        if not self._ask(tr("backups.delete"), tr("backups.delete_confirm", date=self.date_text(backup)),
                         tr("backups.delete"), "danger"):
            return
        profile = self.profile
        self._work(tr("backups.deleting"), lambda: build_delete_plan(profile, [backup.path]), tr("backups.deleted"))

    def _pin(self, backup: Backup):
        try:
            set_pinned(backup.path, not backup.pinned)
        except OSError as exc:
            info(self.ctx, self, self.ctx.tr("backups.title"), str(exc), "error")
        self.refresh()

    def _work(self, busy_text: str, factory, done_text: str):
        self.state.show()
        self.state.busy(busy_text)
        self.setEnabled(False)

        def done(_result):
            self.setEnabled(True)
            self.state.set(done_text, "ok")
            self._changed()

        def failed(error):
            self.setEnabled(True)
            self.state.set(self.ctx.tr("backups.failed"), "error")
            info(self.ctx, self, self.ctx.tr("backups.title"), error, "error")
            self._changed()

        self.ctx.run(run_plan, self.ctx.platform.key, factory, on_done=done, on_error=failed, owner=self)

    def _changed(self):
        self.refresh()
        if self.on_change is not None:
            self.on_change()
