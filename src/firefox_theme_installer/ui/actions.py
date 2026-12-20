"""Export, import and folder actions shared by several pages."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QWidget

from .. import __version__
from ..core.archive import default_export_name, export_theme, import_theme, installed_theme_meta
from .context import AppContext
from .widgets import info


def open_folder(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def _export(profile, dest, report):
    return export_theme(profile, dest, __version__)


def export_installed(ctx: AppContext, parent: QWidget, profile: Path, on_done=None) -> None:
    tr = ctx.tr
    meta = installed_theme_meta(Path(profile))
    start = str(Path.home() / default_export_name(meta))
    dest, _ = QFileDialog.getSaveFileName(parent, tr("export.title"), start, tr("export.filter"))
    if not dest:
        return
    dest = Path(dest)
    if dest.suffix.lower() != ".zip":
        dest = dest.with_name(dest.name + ".zip")

    def done(result):
        info(ctx, parent, tr("export.title"), tr("export.done", count=result.files, path=str(result.path)))
        if on_done:
            on_done(result)

    def failed(error):
        info(ctx, parent, tr("export.failed"), error, "error")

    ctx.run(_export, Path(profile), dest, on_done=done, on_error=failed)


def _import(path, themes_dir, report):
    return import_theme(path, themes_dir)


def import_from(ctx: AppContext, parent: QWidget, path: Path, on_done) -> None:
    """Unpack a theme zip on a worker thread; on_done(theme, files)."""
    tr = ctx.tr

    def failed(error):
        info(ctx, parent, tr("home.import_failed"), error, "error")

    ctx.run(_import, Path(path), ctx.platform.themes_dir,
            on_done=lambda result: on_done(*result), on_error=failed)


def choose_import(ctx: AppContext, parent: QWidget, on_done) -> None:
    tr = ctx.tr
    path, _ = QFileDialog.getOpenFileName(parent, tr("home.import_title"), str(Path.home()), tr("export.filter"))
    if path:
        import_from(ctx, parent, Path(path), on_done)
