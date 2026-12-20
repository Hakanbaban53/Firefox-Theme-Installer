"""The window frame around the pages: the sliding page stack and the side panel."""

from __future__ import annotations

from PySide6.QtCore import Property, QPropertyAnimation, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from .. import ASSETS_DIR, __version__
from . import icons, style
from .context import AppContext
from .icons import app_icon
from .style import ORANGE, PURPLE
from .widgets import label

SIDE_MUTED = style.DARK["MUTED"]  # the sidebar is dark in both modes
SIDE_BORDER = style.DARK["BORDER"]
PAGE_ORDER = ("home", "install", "remove", "status", "settings")
SIDE_WIDTH = 270
SIDE_COMPACT_WIDTH = 80  # icons and step numbers only, for small windows

class _Transition(QWidget):
    """Draws two page snapshots while the stack changes pages.

    Animating the live pages needed an opacity effect on each page, and Qt
    can't nest that with the cards' own shadow effects (warnings and broken
    frames). Pictures of the two pages have no such problem."""

    def __init__(self, parent, old: QPixmap, new: QPixmap, shift: int):
        super().__init__(parent)
        self.old, self.new, self.shift = old, new, shift
        self._t = 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(parent.rect())

    def get_t(self) -> float:
        return self._t

    def set_t(self, value: float) -> None:
        self._t = value
        self.update()

    t = Property(float, get_t, set_t)

    def paintEvent(self, _):  # noqa: N802 (Qt name)
        p = QPainter(self)
        t = self._t
        out_end, in_start = 0.4, 0.45  # old page gone before the new one shows
        if t < out_end:
            k = t / out_end
            p.setOpacity(1.0 - k)
            p.drawPixmap(int(-self.shift / 2 * k), 0, self.old)
        elif t > in_start:
            k = (t - in_start) / (1.0 - in_start)
            ease = 1 - (1 - k) ** 3  # ease out
            p.setOpacity(k)
            p.drawPixmap(int(self.shift * (1 - ease)), 0, self.new)


class SlidingStack(QStackedWidget):
    """QStackedWidget that slides and fades pages in.

    target() is the page being shown, even while its slide is still running, so a
    second click during the animation finishes the first slide instead of starting
    from a stale page."""

    def __init__(self):
        super().__init__()
        self._anim = None
        self._overlay = None

    def target(self) -> int:
        return self._target if self._anim is not None else self.currentIndex()

    def setCurrentIndex(self, index: int):  # noqa: N802 (Qt name)
        self._end_slide()
        super().setCurrentIndex(index)

    def _end_slide(self):
        if self._anim is not None:
            anim, self._anim = self._anim, None
            anim.stop()
            self._finish()

    def _finish(self):
        QStackedWidget.setCurrentIndex(self, self._target)
        self.widget(self._target).show()
        if self._overlay is not None:
            self._overlay.hide()
            self._overlay.deleteLater()
            self._overlay = None

    def slide_to(self, index: int, duration: int = 280):
        """The old page slides a little and fades out, then the new one slides
        in. The fades don't overlap, so two pages' texts never mix."""
        self._end_slide()
        current = self.currentIndex()
        if index == current or not self.isVisible():
            super().setCurrentIndex(index)
            return
        old, new = self.widget(current), self.widget(index)
        new.setGeometry(self.rect())
        if new.layout() is not None:
            new.layout().activate()
        old_shot, new_shot = old.grab(), new.grab()
        shift = int(self.width() * 0.12) * (1 if index > current else -1)
        self._target = index
        QStackedWidget.setCurrentIndex(self, index)
        new.hide()  # the overlay shows its picture until the slide ends
        self._overlay = _Transition(self, old_shot, new_shot, shift)
        self._overlay.show()
        self._overlay.raise_()
        anim = QPropertyAnimation(self._overlay, b"t", self)
        anim.setDuration(duration)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)

        def done():
            if self._anim is anim:
                self._anim = None
                self._finish()

        anim.finished.connect(done)
        self._anim = anim
        anim.start(QPropertyAnimation.DeleteWhenStopped)


class Steps(QWidget):
    """Choose a theme -> Check folders -> Apply, with the current one lit."""

    def __init__(self, labels):
        super().__init__()
        self.labels = labels
        self.current = 0
        self.compact = False
        self.setFixedHeight(len(labels) * 52)
        self.setToolTip("\n".join(f"{i + 1}. {t}" for i, t in enumerate(labels)))

    def set_step(self, index: int):
        self.current = index
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        d = 28
        for i, text in enumerate(self.labels):
            y = i * 52
            circle = QRectF(0, y, d, d)
            if i < len(self.labels) - 1:  # connector line
                p.setPen(QPen(QColor(PURPLE if i < self.current else "#4A4356"), 2))
                p.drawLine(int(d / 2), int(y + d + 4), int(d / 2), int(y + 52 - 4))
            if i == self.current:
                grad = QLinearGradient(circle.topLeft(), circle.bottomRight())
                grad.setColorAt(0, QColor(ORANGE))
                grad.setColorAt(1, QColor(PURPLE))
                p.setPen(Qt.NoPen)
                p.setBrush(grad)
                p.drawEllipse(circle)
                p.setPen(QColor("white"))
                p.drawText(circle, Qt.AlignCenter, str(i + 1))
            elif i < self.current:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(PURPLE))
                p.drawEllipse(circle)
                p.drawPixmap(int(circle.x() + 6), int(circle.y() + 6), icons.pixmap("check", "#FFFFFF", 16, 3))
            else:
                p.setPen(QPen(QColor("#5A5266"), 1.5))
                p.setBrush(QColor(23, 20, 28, 160))
                p.drawEllipse(circle)
                p.setPen(QColor(SIDE_MUTED))
                p.drawText(circle, Qt.AlignCenter, str(i + 1))
            if self.compact:
                continue  # numbers only; the tooltip names the steps
            font = p.font()
            font.setBold(i == self.current)
            font.setPixelSize(14)
            p.setFont(font)
            p.setPen(QColor("white" if i <= self.current else SIDE_MUTED))
            p.drawText(QRectF(d + 12, y, self.width() - d - 12, d), Qt.AlignVCenter | Qt.AlignLeft, text)


class Sidebar(QWidget):
    """The original artwork, darkened, with the logo, steps and Settings.
    It stays dark in light mode, like many apps' navigation panes."""

    def __init__(self, ctx: AppContext, on_settings):
        super().__init__()
        tr = ctx.tr
        self.setFixedWidth(SIDE_WIDTH)
        self.art = QPixmap(str(ASSETS_DIR / "installer_img.png"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 28, 26, 22)
        lay.setSpacing(0)

        brand = QHBoxLayout()
        brand.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(app_icon(40))
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label(tr("app.title"), "AppName", wrap=True))
        names.addWidget(label(tr("app.tagline"), "AppTag", wrap=True))
        brand.addLayout(names, 1)
        self.names = [names.itemAt(i).widget() for i in range(names.count())]
        lay.addLayout(brand)
        lay.addSpacing(44)

        self.steps = Steps([tr("steps.choose"), tr("steps.configure"), tr("steps.finish")])
        lay.addWidget(self.steps)
        lay.addStretch()

        self.settings_button = QPushButton(f"\u2002{tr('nav.settings')}")
        self.settings_button.setObjectName("SideButton")
        self.settings_button.setCheckable(True)
        self.settings_button.setCursor(Qt.PointingHandCursor)
        self.settings_button.setIcon(icons.icon("sliders", "#E8E3EE", 18, "#8C8496"))
        self.settings_button.setIconSize(QSize(18, 18))
        self.settings_button.clicked.connect(on_settings)
        lay.addWidget(self.settings_button)
        lay.addSpacing(12)
        self.version = label(tr("app.version", version=__version__), "AppTag")
        lay.addWidget(self.version)
        self.layout_ = lay
        self.settings_text = self.settings_button.text()
        self.settings_button.setToolTip(tr("nav.settings"))
        self.compact = False

    def set_compact(self, compact: bool) -> None:
        """Small windows: a narrow strip with the logo, step numbers and the
        Settings icon; full size: names and texts too."""
        if compact == self.compact:
            return
        self.compact = compact
        self.setFixedWidth(SIDE_COMPACT_WIDTH if compact else SIDE_WIDTH)
        margin = 20 if compact else 26
        self.layout_.setContentsMargins(margin, 28, margin, 22)
        for w in (*self.names, self.version):
            w.setVisible(not compact)
        self.settings_button.setText("" if compact else self.settings_text)
        self.steps.compact = compact
        self.steps.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if not self.art.isNull():
            scaled = self.art.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x = (scaled.width() - self.width()) // 2
            y = (scaled.height() - self.height()) // 2
            p.drawPixmap(0, 0, scaled, x, y, self.width(), self.height())
        shade = QLinearGradient(0, 0, 0, self.height())
        shade.setColorAt(0.0, QColor(23, 20, 28, 235))
        shade.setColorAt(0.45, QColor(23, 20, 28, 120))
        shade.setColorAt(1.0, QColor(23, 20, 28, 225))
        p.fillRect(self.rect(), shade)
        p.setPen(QColor(SIDE_BORDER))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
