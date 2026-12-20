"""Painted controls: the spinner, the toggle switch and the status line."""

from __future__ import annotations

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QWidget

from .. import icons, style
from .basics import label


# spinner -------------------------------------------------------------------
class Spinner(QWidget):
    """A painted arc that spins in the accent colors (replaces the old GIF)."""

    def __init__(self, size: int = 22, width: float = 3.0, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._angle = 0
        self._width = width
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def start(self):
        self._timer.start()
        self.show()

    def stop(self):
        self._timer.stop()

    def _tick(self):
        self._angle = (self._angle + 6) % 360
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self._width
        rect = QRectF(w, w, self.width() - 2 * w, self.height() - 2 * w)
        p.setPen(QPen(QColor(style.T.SPINNER_TRACK), w))
        p.drawEllipse(rect)
        grad = QConicalGradient(rect.center(), -self._angle)
        grad.setColorAt(0.0, QColor(style.ORANGE))
        grad.setColorAt(0.35, QColor(style.PURPLE))
        grad.setColorAt(0.75, QColor(0, 0, 0, 0))
        pen = QPen()
        pen.setBrush(grad)
        pen.setWidthF(w)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, int(-self._angle * 16), int(-270 * 16))


# toggle switch -------------------------------------------------------------
class Toggle(QCheckBox):
    """A pill-shaped switch with its label on the right."""

    TRACK_W, TRACK_H = 38, 22

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)  # focus ring only when tabbing, not on click
        self._pos = 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _get_knob(self):
        return self._pos

    def _set_knob(self, value):
        self._pos = value
        self.update()

    knob = Property(float, _get_knob, _set_knob)

    def _animate(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on):  # jump without animation when set from code before showing
        super().setChecked(on)
        if not self.isVisible():
            self._pos = 1.0 if on else 0.0

    def sizeHint(self):
        fm = self.fontMetrics()
        return QSize(self.TRACK_W + 10 + fm.horizontalAdvance(self.text()) + 4, max(self.TRACK_H, fm.height()) + 4)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        y = (self.height() - self.TRACK_H) / 2
        track = QRectF(0, y, self.TRACK_W, self.TRACK_H)
        enabled = self.isEnabled()
        off = QColor(style.T.TOGGLE_OFF)
        on = QColor(style.PURPLE if enabled else style.T.TOGGLE_OFF_DISABLED)
        color = QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos),
        )
        p.setPen(QPen(QColor(style.T.BORDER_HOVER), 1) if self._pos < 0.5 else Qt.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(track, self.TRACK_H / 2, self.TRACK_H / 2)
        if self.hasFocus() and self.focusPolicy() != Qt.NoFocus:  # keyboard focus ring
            p.setPen(QPen(QColor(style.ORANGE), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(track.adjusted(-2.5, -2.5, 2.5, 2.5), self.TRACK_H / 2 + 2.5, self.TRACK_H / 2 + 2.5)
        d = self.TRACK_H - 6
        x = 3 + (self.TRACK_W - d - 6) * self._pos
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF" if enabled else style.T.KNOB_DISABLED))
        p.drawEllipse(QRectF(x, y + 3, d, d))
        p.setPen(QColor(style.T.TEXT if enabled else style.T.FAINT))
        text_rect = self.rect().adjusted(self.TRACK_W + 10, 0, 0, 0)
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self.text())


# state line ----------------------------------------------------------------
def tones():
    T = style.T
    return {"": (T.MUTED, "info"), "ok": (T.SUCCESS, "check-circle"), "error": (T.DANGER, "alert"),
            "accent": (T.ACCENT_TEXT, "sparkles")}


class StateLine(QWidget):
    """An icon or spinner followed by a status text."""

    def __init__(self, parent=None, big: bool = False):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        size = 44 if big else 20
        self._size = size
        self.spinner = Spinner(size, 4.0 if big else 2.6)
        self.spinner.hide()
        self.icon = QLabel()
        self.icon.setFixedSize(size, size)
        self.text = label("", "BigState" if big else "StateText", wrap=True)
        lay.addWidget(self.spinner)
        lay.addWidget(self.icon)
        lay.addWidget(self.text, 1)

    def set(self, text: str, tone: str = "", icon_name: str | None = None):
        color, default_icon = tones().get(tone, tones()[""])
        self.spinner.stop()
        self.spinner.hide()
        self.icon.show()
        self.icon.setPixmap(icons.pixmap(icon_name or default_icon, color, self._size))
        self.text.setText(text)
        self.text.setStyleSheet(f"color: {color if tone else style.T.TEXT};")

    def busy(self, text: str):
        self.icon.hide()
        self.spinner.start()
        self.text.setText(text)
        self.text.setStyleSheet(f"color: {style.T.TEXT};")
