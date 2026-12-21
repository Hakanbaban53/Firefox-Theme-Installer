"""Small building blocks: buttons, cards, labels, tiles, the OS chip."""

from __future__ import annotations

import html

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import icons, style
from ..context import AppContext


def icon_color(kind: str) -> str:
    T = style.T
    return {"primary": "#FFFFFF", "danger": T.DANGER, "ghost": T.MUTED, "link": T.LINK}.get(kind, T.TEXT)


# basic building blocks ---------------------------------------------------
def button(text: str = "", icon: str | None = None, kind: str = "secondary", tip: str = "",
           icon_right: bool = False) -> QPushButton:
    # a thin space between icon and text; Qt has no style property for it
    if icon and text:
        text = f"{text}\u2002" if icon_right else f"\u2002{text}"
    b = QPushButton(text)
    if icon_right:
        b.setLayoutDirection(Qt.RightToLeft)
    b.setProperty("kind", kind)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.TabFocus)  # a click shouldn't leave a focus border behind
    if tip:
        b.setAccessibleName(tip)
    if icon:
        b.setIcon(icons.icon(icon, icon_color(kind), 18, style.T.FAINT))
        b.setIconSize(QSize(18, 18))
    if tip:
        b.setToolTip(tip)
    return b


def table_frame(table: QWidget, inset: int = 6) -> QFrame:
    """Put a table in a rounded frame.

    Qt paints a table's header, row colors and selection over its own
    border-radius (they are child widgets, not clipped by the style sheet),
    so the corners looked square. The frame draws the rounded border and the
    table sits `inset` pixels inside it, clear of the curve."""
    frame = QFrame()
    frame.setObjectName("TableFrame")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(inset, inset, inset, inset)
    lay.setSpacing(0)
    lay.addWidget(table)
    return frame


def card(margins=(20, 18, 20, 18), spacing=12, vertical=True) -> tuple[QFrame, QVBoxLayout | QHBoxLayout]:
    frame = QFrame()
    frame.setObjectName("Card")
    lay = QVBoxLayout(frame) if vertical else QHBoxLayout(frame)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return frame, lay


def divider() -> QFrame:
    d = QFrame()
    d.setObjectName("Divider")
    return d


def label(text: str = "", name: str | None = None, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if name:
        lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def link_label(text: str, links: dict[str, tuple[str, str]], name: str | None = "Faint") -> QLabel:
    """A label with links in it: link_label("Theme list from {store}", {"store": ("FirefoxCSS-Store", url)}).

    Only http(s) links are made clickable; they open in the browser."""
    parts = {}
    for key, (shown, url) in links.items():
        shown = html.escape(shown)
        if url and url.startswith(("https://", "http://")):
            parts[key] = f'<a href="{html.escape(url, quote=True)}" style="color:{style.T.LINK}; text-decoration:none">{shown}</a>'
        else:
            parts[key] = shown
    lbl = label("", name, wrap=True)
    lbl.setTextFormat(Qt.RichText)
    lbl.setText(html.escape(text).format(**parts))
    lbl.setOpenExternalLinks(True)
    lbl.setTextInteractionFlags(Qt.TextBrowserInteraction)
    return lbl


def notice(text: str, icon: str = "alert") -> QFrame:
    """A yellow note with an icon: something to know, not an error."""
    frame = QFrame()
    frame.setObjectName("Notice")
    lay = QHBoxLayout(frame)
    lay.setContentsMargins(12, 8, 12, 8)
    lay.setSpacing(10)
    ic = QLabel()
    ic.setPixmap(icons.pixmap(icon, style.T.WARNING, 18))
    lay.addWidget(ic, 0, Qt.AlignTop)
    frame.text = label(text, wrap=True)
    lay.addWidget(frame.text, 1)
    return frame


def icon_tile(name: str, size: int = 48, gradient: bool = True) -> QFrame:
    tile = QFrame()
    tile.setObjectName("IconTile" if gradient else "IconTileMuted")
    tile.setFixedSize(size, size)
    lay = QHBoxLayout(tile)
    lay.setContentsMargins(0, 0, 0, 0)
    img = QLabel()
    img.setAlignment(Qt.AlignCenter)
    img.setPixmap(icons.pixmap(name, "#FFFFFF" if gradient else style.T.MUTED, int(size * 0.48)))
    lay.addWidget(img)
    tile.icon_label = img
    return tile


def page_header(title: str, subtitle: str = "") -> QWidget:
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    lay.addWidget(label(title, "Title"))
    if subtitle:
        lay.addWidget(label(subtitle, "Subtitle", wrap=True))
    return box


def os_chip(ctx: AppContext) -> QFrame:
    chip = QFrame()
    chip.setObjectName("Chip")
    lay = QHBoxLayout(chip)
    lay.setContentsMargins(10, 4, 12, 4)
    lay.setSpacing(8)
    logo = QLabel()
    logo.setPixmap(QPixmap(ctx.asset(ctx.platform.icon)).scaled(16, 18, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    lay.addWidget(logo)
    lay.addWidget(label(ctx.platform.display_name))
    chip.setToolTip(ctx.tr("home.os_label"))
    return chip


def soft_shadow(widget: QWidget, blur: int = 40, alpha: int = 110) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, 8)
    effect.setColor(QColor(0, 0, 0, min(alpha, style.T.SHADOW)))
    widget.setGraphicsEffect(effect)
