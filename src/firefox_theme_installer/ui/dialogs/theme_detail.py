"""Theme details: screenshots, author, stars, last update and links."""

from __future__ import annotations

from PySide6.QtCore import QDate, QLocale, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ...core.catalog import Theme
from ...core.images import cached_image
from .. import icons, style
from ..context import AppContext
from ..widgets import FlowRow, Spinner, button, label, link_label

IMAGE_SIZE = QSize(640, 360)  # preferred size; it shrinks with the window
MIN_IMAGE_WIDTH = 340


def load_image(url, cache_dir, report):
    return cached_image(url, cache_dir)


class ImagePanel(QWidget):
    """Rounded screenshot area that crops the image to fill it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(MIN_IMAGE_WIDTH, MIN_IMAGE_WIDTH * 9 // 16)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.pixmap: QPixmap | None = None
        self.text = ""
        lay = QVBoxLayout(self)
        self.spinner = Spinner(36, 4)
        lay.addWidget(self.spinner, 0, Qt.AlignCenter)

    def sizeHint(self):  # noqa: N802 (Qt name)
        return IMAGE_SIZE

    def resizeEvent(self, event):  # noqa: N802 (Qt name)
        # keep 16:9 at any width (a dialog's layout ignores height-for-width)
        height = max(self.minimumWidth() * 9 // 16, event.size().width() * 9 // 16)
        if self.height() != height:
            self.setFixedHeight(height)
        super().resizeEvent(event)

    def set_pixmap(self, pixmap: QPixmap | None, text: str = ""):
        self.spinner.stop()
        self.spinner.hide()
        self.pixmap, self.text = pixmap, text
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, 16, 16)
        p.setClipPath(path)
        p.fillRect(rect, QColor(style.T.SURFACE))
        if self.pixmap and not self.pixmap.isNull():
            scaled = self.pixmap.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x = (scaled.width() - self.width()) // 2
            y = (scaled.height() - self.height()) // 2
            p.drawPixmap(0, 0, scaled, x, y, self.width(), self.height())
        elif self.text:
            ic = icons.pixmap("image", style.T.FAINT, 48)
            p.drawPixmap(int(rect.center().x() - 24), int(rect.center().y() - 40), ic)
            p.setPen(QColor(style.T.FAINT))
            p.drawText(rect.adjusted(0, 40, 0, 0), Qt.AlignCenter, self.text)


class ThemeDetailDialog(QDialog):
    """Screenshots, facts and links for one theme, and who made it."""

    def __init__(self, ctx: AppContext, theme: Theme, parent=None):
        super().__init__(parent)
        tr = ctx.tr
        self.ctx = ctx
        self.theme = theme
        self.images = theme.images or ([theme.image] if theme.image else [])
        self.index = 0
        self.cache: dict[int, bytes | None] = {}
        self.setWindowTitle(tr("detail.title_prefix", title=theme.title))
        self.setModal(True)
        self.setMinimumWidth(MIN_IMAGE_WIDTH + 44)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 22, 22, 20)
        lay.setSpacing(12)

        self.panel = ImagePanel()
        lay.addWidget(self.panel)
        lay.addLayout(self._gallery_bar())

        lay.addWidget(label(theme.title, "ThemeName"))
        facts = self._facts()
        if facts is not None:
            lay.addWidget(facts)
        if theme.description and theme.description != theme.title:
            lay.addWidget(label(theme.description, "Muted", wrap=True))
        if theme.tags:
            lay.addWidget(self._tags())
        if theme.accessible is False:
            warn = label(tr("picker.unreachable"), wrap=True)
            warn.setStyleSheet(f"color: {style.T.WARNING};")
            lay.addWidget(warn)
        credit = tr("detail.credit") if theme.slug else tr("detail.custom_credit")
        lay.addWidget(label(credit, "Faint", wrap=True))
        lay.addStretch()
        lay.addLayout(self._buttons())
        self.resize(684, self.sizeHint().height())
        # start with the dialog focused, so Left/Right go through the screenshots
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus()
        self._show(0)

    # parts ---------------------------------------------------------------
    def _gallery_bar(self) -> QHBoxLayout:
        tr = self.ctx.tr
        bar = QHBoxLayout()
        bar.addStretch()
        self.prev_image = button("", "chevron-left", "icon", tr("detail.prev_image"))
        self.prev_image.clicked.connect(lambda: self._show(self.index - 1))
        self.counter = label("", "Faint")
        self.next_image = button("", "chevron-right", "icon", tr("detail.next_image"))
        self.next_image.clicked.connect(lambda: self._show(self.index + 1))
        for w in (self.prev_image, self.counter, self.next_image):
            bar.addWidget(w)
            w.setVisible(len(self.images) > 1)
        bar.addStretch()
        return bar

    def _facts(self) -> QWidget | None:
        """Author, stars and last update, each with an icon."""
        tr, theme = self.ctx.tr, self.theme
        items = []
        if theme.author:
            items.append(("user", link_label(tr("detail.by", author="{author}"),
                                              {"author": (theme.author, theme.author_url)}, "Muted")))
        if theme.stars is not None:
            items.append(("star", label(tr("detail.stars", count=f"{theme.stars:,}"), "Muted")))
        if theme.updated_date is not None:
            d = theme.updated_date
            text = QLocale(tr.lang).toString(QDate(d.year, d.month, d.day), QLocale.LongFormat)
            items.append(("calendar", label(tr("detail.updated", date=text), "Muted")))
        if not items:
            return None
        holder = QWidget()
        row = FlowRow(holder)
        for icon_name, lbl in items:
            cell = QWidget()
            cl = QHBoxLayout(cell)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(6)
            ic = QLabel()
            ic.setPixmap(icons.pixmap(icon_name, style.ORANGE if icon_name == "star" else style.T.FAINT, 16))
            cl.addWidget(ic)
            cl.addWidget(lbl)
            row.add(cell)
        return holder

    def _tags(self) -> QWidget:
        holder = QWidget()
        row = FlowRow(holder)
        tag_icon = QLabel()
        tag_icon.setPixmap(icons.pixmap("tag", style.T.FAINT, 16))
        tag_icon.setToolTip(self.ctx.tr("detail.tags"))
        row.add(tag_icon)
        for tag in self.theme.tags:
            row.add(label(tag, "Tag"))
        return holder

    def _buttons(self) -> QHBoxLayout:
        tr, theme = self.ctx.tr, self.theme
        row = QHBoxLayout()
        row.setSpacing(8)
        links = [("detail.store_page", "layers", theme.store_page), ("detail.homepage", "globe", theme.homepage)]
        for key, icon_name, url in links:
            if url:
                b = button(tr(key), icon_name, "ghost")
                b.setToolTip(url)
                b.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
                row.addWidget(b)
        row.addStretch()
        close = button(tr("dialog.close"), kind="ghost")
        close.clicked.connect(self.accept)
        open_button = button(tr("detail.repository"), "external", "primary")
        open_button.setToolTip(theme.link)
        open_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(theme.link)))
        open_button.setEnabled(theme.link.startswith(("https://", "http://")))  # imported themes may have none
        row.addWidget(close)
        row.addWidget(open_button)
        return row

    # screenshots -------------------------------------------------------------
    def _show(self, index: int):
        if not self.images:
            self.panel.set_pixmap(None, self.ctx.tr("detail.failed_image"))
            return
        self.index = index % len(self.images)
        self.counter.setText(self.ctx.tr("detail.image_count", index=self.index + 1, total=len(self.images)))
        if self.index in self.cache:
            self._set(self.index, self.cache[self.index])
            return
        self.panel.pixmap = None
        self.panel.spinner.show()
        self.panel.spinner.start()
        i = self.index
        self.ctx.run(load_image, self.images[i], self.ctx.platform.image_cache_dir, light=True, owner=self,
                     on_done=lambda data: self._set(i, data), on_error=lambda _e: self._set(i, None))

    def _set(self, index: int, data):
        self.cache[index] = data
        if index != self.index:
            return  # the user moved on to another screenshot meanwhile
        pixmap = QPixmap()
        if data and pixmap.loadFromData(data):
            self.panel.set_pixmap(pixmap)
        else:
            self.panel.set_pixmap(None, self.ctx.tr("detail.failed_image"))

    def keyPressEvent(self, event):  # noqa: N802 (Qt name)
        if event.key() == Qt.Key_Left and len(self.images) > 1:
            self._show(self.index - 1)
        elif event.key() == Qt.Key_Right and len(self.images) > 1:
            self._show(self.index + 1)
        else:
            super().keyPressEvent(event)
