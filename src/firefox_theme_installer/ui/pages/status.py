from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar

from ...core.fileops import Executor
from ...core.installer import InstallOptions, build_install_plan, build_remove_plan
from .. import icons, style
from ..widgets import StateLine, button, card, info, label, soft_shadow
from . import Page


def run_plan(os_key, plan_factory, report):
    """Worker: build the plan (reads the profile) and run it."""
    plan = plan_factory()
    return Executor(os_key).run(
        plan,
        log=lambda line: report(("log", line)),
        progress=lambda done, total: report(("progress", done, total)),
    )


class StatusPage(Page):
    step = 2

    def __init__(self, ctx, window):
        tr = ctx.tr
        super().__init__(ctx, window, tr("status.header"))
        self.title = self.findChild(QLabel, "Title")
        self.mode = None
        self.ok = False

        state_card, sl = card(margins=(24, 22, 24, 22), spacing=16)
        soft_shadow(state_card)
        self.action = StateLine(big=True)
        sl.addWidget(self.action)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        sl.addWidget(self.progress)
        self.counter = label("", "Faint")
        sl.addWidget(self.counter)
        self.layout_.addWidget(state_card)

        log_card, ll = card(margins=(0, 0, 0, 0), spacing=0)
        head = QHBoxLayout()
        head.setContentsMargins(16, 10, 16, 10)
        head.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("terminal", style.T.MUTED, 16))
        head.addWidget(ic)
        head.addWidget(label(tr.caps("status.log"), "Eyebrow"))
        head.addStretch()
        ll.addLayout(head)
        self.output = QPlainTextEdit()
        self.output.setObjectName("Console")
        self.output.setReadOnly(True)
        ll.addWidget(self.output, 1)
        self.layout_.addWidget(log_card, 1)

        self.back = button(tr("nav.back"), "arrow-left", "secondary")
        self.back.clicked.connect(lambda: window.show_page(self.mode or "home"))
        self.finish = button(tr("nav.finish"), "check", "primary")
        self.finish.clicked.connect(self.on_finish)
        self.bottom_bar([self.exit_button(), self.back, self.finish])

    def enter(self, mode: str = "install", **params):
        tr = self.ctx.tr
        self.mode, self.ok = mode, False
        self.nothing = False
        self.title.setText(tr("status.header" if mode == "install" else "status.header_remove"))
        self.output.clear()
        self.progress.setValue(0)
        self.counter.clear()
        self.back.setEnabled(False)
        self.finish.setEnabled(False)
        self.action.busy(tr("status.installing" if mode == "install" else "status.removing"))

        if mode == "install":
            files = params["files"]
            opts = InstallOptions(
                theme_dir=files.chrome_dir,
                profile_dir=params["profile"],
                app_dir=params.get("app_dir"),
                autoconfig_dir=self.ctx.platform.autoconfig_dir,
                use_script_loader=params.get("use_csl", False),
                theme=params.get("theme"),
                theme_user_js=files.user_js,
                backup_existing=self.ctx.settings.get("backup_chrome"),
                keep_backups=self.ctx.settings.get("keep_backups"),
            )
            factory = lambda: build_install_plan(opts)  # noqa: E731
        else:
            profile, app_dir = params["profile"], params.get("app_dir")
            remove_csl = params.get("remove_csl", True)
            keep_backup, keep = params.get("keep_backup", False), self.ctx.settings.get("keep_backups")
            factory = lambda: build_remove_plan(profile, app_dir, remove_csl, keep_backup, keep)  # noqa: E731

        self.ctx.run(run_plan, self.ctx.platform.key, factory,
                     on_progress=self._report, on_done=self._done, on_error=self._error)

    def _report(self, msg):
        if msg[0] == "log":
            self.output.appendPlainText(msg[1])
        elif msg[0] == "progress":
            _, done, total = msg
            self.progress.setValue(int(100 * done / max(total, 1)))
            self.counter.setText(f"{done} / {total}")

    def _done(self, result):
        self.nothing = result.ok and result.done == 0
        self._finish_ui(result.ok)

    def _error(self, error):
        self.output.appendPlainText(f"Error: {error}")
        self._finish_ui(False)

    def _finish_ui(self, ok: bool):
        tr = self.ctx.tr
        install = self.mode == "install"
        # The old page always said "successful", even when copying failed.
        if ok and self.nothing and not install:
            self.progress.setValue(100)
            self.action.set(tr("status.nothing"), "", "info")
        elif ok:
            self.progress.setValue(100)
            self.action.set(tr("status.install_ok" if install else "status.remove_ok"), "ok")
            self.window_.sidebar.steps.set_step(3)  # every step ticked
        else:
            self.action.set(tr("status.install_failed" if install else "status.remove_failed"), "error")
        self.back.setEnabled(True)
        self.finish.setEnabled(True)
        self.ok = ok

    def on_finish(self):
        tr = self.ctx.tr
        if self.mode == "install" and self.ok:
            info(self.ctx, self, tr("dialog.done_title"), tr("dialog.done_text"))
        self.window_.quit_without_asking()

