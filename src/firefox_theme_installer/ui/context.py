"""Shared state handed to every page and dialog, plus the background-task helper."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import shiboken6
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from .. import ASSETS_DIR
from ..core.i18n import Translator
from ..core.logs import get_logger
from ..core.platform import PlatformInfo
from ..core.settings import Settings

log = get_logger("tasks")


@dataclass
class AppContext:
    platform: PlatformInfo
    settings: Settings
    tr: Translator
    tasks: list = field(default_factory=list)
    catalog: object = None  # ThemeCatalog, kept for the session once loaded
    preview: object = None  # the running PreviewSession, so any page (or quitting) can close it

    def asset(self, name: str) -> str:
        return str(ASSETS_DIR / name)

    @property
    def busy(self) -> bool:
        """True while a task that changes files or the selected theme runs.

        Light tasks (cache size, update check) don't count, so they never block
        a language or theme-mode switch."""
        return any(t.running and not t.light for t in self.tasks)

    def run(
        self,
        fn: Callable,
        *args,
        on_done: Callable | None = None,
        on_error: Callable | None = None,
        on_progress: Callable | None = None,
        light: bool = False,
        owner: QObject | None = None,
        **kwargs,
    ) -> Task:
        """Run fn(*args, report=..., **kwargs) on a worker thread.

        All callbacks fire on the GUI thread through Qt signals. The tkinter
        version changed widgets straight from worker threads, which tkinter
        does not support and which caused random freezes and errors.
        """
        task = Task(fn, args, kwargs)
        task.light = light

        def guard(callback):
            # Skip callbacks whose page was deleted meanwhile (the window rebuilds
            # itself when the language or the theme mode changes).
            if owner is None:
                return callback
            return lambda *a: callback(*a) if shiboken6.isValid(owner) else None

        if on_done:
            task.signals.done.connect(guard(on_done))
        if on_error:
            task.signals.failed.connect(guard(on_error))
        if on_progress:
            task.signals.progress.connect(guard(on_progress))
        task.signals.finished.connect(lambda: self.tasks.remove(task) if task in self.tasks else None)
        self.tasks.append(task)
        QThreadPool.globalInstance().start(task)
        return task


class TaskSignals(QObject):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(object)
    finished = Signal()


class Task(QRunnable):
    def __init__(self, fn, args, kwargs):
        super().__init__()
        self.setAutoDelete(False)
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = TaskSignals()
        self.running = True
        self.light = False

    def run(self):
        try:
            result = self.fn(*self.args, report=self._emit(self.signals.progress), **self.kwargs)
        except Exception as exc:  # shown to the user, logged for bug reports
            log.exception("Background task %s failed", getattr(self.fn, "__name__", self.fn))
            self.running = False
            self._emit(self.signals.failed)(str(exc) or exc.__class__.__name__)
        else:
            self.running = False
            self._emit(self.signals.done)(result)
        finally:
            self.running = False
            self._emit(self.signals.finished)()

    @staticmethod
    def _emit(signal):
        """Emit, unless the app is shutting down and the receiver is gone."""
        def emit(*args):
            try:
                signal.emit(*args)
            except RuntimeError:
                pass  # "Signal source has been deleted": nobody is listening any more
        return emit
