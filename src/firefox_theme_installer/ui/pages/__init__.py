from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..context import AppContext
from ..widgets import button, os_chip, page_header


class Page(QWidget):
    """Base page: header on top, content in the middle, action bar at the
    bottom. `window` is the MainWindow (for navigation)."""

    step = 0  # which sidebar step this page belongs to
    NARROW = 700  # page width under which margins shrink and rows stack

    def __init__(self, ctx: AppContext, window, title: str, subtitle: str = ""):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self.window_ = window
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QWidget()
        self.layout_ = QVBoxLayout(body)
        self.layout_.setContentsMargins(36, 32, 36, 20)
        self.layout_.setSpacing(18)
        self.layout_.addWidget(page_header(title, subtitle))
        outer.addWidget(body, 1)
        self._outer = outer
        self._bar_layout = None
        self.narrow = False

    def enter(self, **params):
        """Called each time the page is shown."""

    def bottom_bar(self, buttons, show_os: bool = True):
        """OS chip on the left, the given buttons on the right."""
        bar = QWidget()
        bar.setObjectName("BottomBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(36, 14, 36, 18)
        self._bar_layout = lay
        lay.setSpacing(10)
        if show_os:
            lay.addWidget(os_chip(self.ctx))
        lay.addStretch()
        for b in buttons:
            lay.addWidget(b)
        self._outer.addWidget(bar)

    def resizeEvent(self, event):  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        narrow = event.size().width() < self.NARROW
        if narrow != self.narrow:
            self.narrow = narrow
            side = 20 if narrow else 36
            self.layout_.setContentsMargins(side, 24 if narrow else 32, side, 16 if narrow else 20)
            if self._bar_layout is not None:
                self._bar_layout.setContentsMargins(side, 12 if narrow else 14, side, 14 if narrow else 18)
            self.on_narrow(narrow)

    def on_narrow(self, narrow: bool):
        """Pages rearrange themselves here for small windows."""

    def exit_button(self):
        b = button(self.ctx.tr("nav.exit"), "power", "ghost")
        b.clicked.connect(self.window_.close)
        return b
