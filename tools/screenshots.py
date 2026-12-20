"""Render every page and dialog offscreen with sample data and save PNGs.

    QT_QPA_PLATFORM=offscreen python tools/screenshots.py docs/screenshots [lang] [dark|light] [WIDTHxHEIGHT]

Uses a throwaway HOME with a fake Firefox profile and a fake theme list, so
it needs no network and touches nothing real.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs" / "screenshots")
LANG = sys.argv[2] if len(sys.argv) > 2 else "en"
MODE = sys.argv[3] if len(sys.argv) > 3 else "dark"
SIZE = tuple(int(x) for x in (sys.argv[4] if len(sys.argv) > 4 else "1120x720").split("x"))
OUT.mkdir(parents=True, exist_ok=True)

home = Path(tempfile.mkdtemp(prefix="fti-shot-"))
os.environ["HOME"] = str(home)
os.environ["XDG_CACHE_HOME"] = str(home / ".cache")
os.environ["XDG_CONFIG_HOME"] = str(home / ".config")
ff = home / ".mozilla" / "firefox"
(ff / "abcd.default-release" / "chrome").mkdir(parents=True)
(ff / "work.profile").mkdir(parents=True)
(ff / "profiles.ini").write_text("[InstallX]\nDefault=abcd.default-release\n\n[Profile0]\nName=default-release\nIsRelative=1\nPath=abcd.default-release\n\n[Profile1]\nName=work\nIsRelative=1\nPath=work.profile\n")
(ff / "abcd.default-release" / "chrome" / "selected_theme_data.json").write_text(json.dumps(
    {"title": "RealFire", "link": "https://github.com/Hakanbaban53/RealFire", "description": "Red Firefox theme", "image": None, "tags": ["dark"]}))

from firefox_theme_installer.core.platform import get_platform  # noqa: E402

platform = get_platform()
platform.catalog_file.parent.mkdir(parents=True, exist_ok=True)
sample = [
    {"title": n, "slug": n.lower().replace(" ", "-"), "repository": f"https://github.com/{o}/{n}", "description": d,
     "tags": t, "screenshots": [{"src": f"/assets/img/themes/{n.lower()}-{k}.png"} for k in (1, 2)],
     "stats": {"stars": st, "updatedAt": up, "accessible": n != "SoftGlass"}}
    for n, o, d, t, st, up in [
        ("RealFire", "Hakanbaban53", "A red, rounded Firefox theme with a sidebar", ["dark", "rounded"], 214, "2026-12-18T09:00:00Z"),
        ("Minimal-Fox", "mina", "Clean one-line toolbar", ["minimal", "oneline"], 1380, "2026-11-02T09:00:00Z"),
        ("CascadeLike", "casc", "Keyboard-centered layout with a single bar", ["oneline", "keyboard"], 3120, "2026-12-10T09:00:00Z"),
        ("Mocha", "beans", "Warm brown colors for long sessions", ["dark", "colors"], 57, "2025-06-21T09:00:00Z"),
        ("SoftGlass", "glassy", "Blurred translucent panels", ["light", "glass"], 9, "2024-03-01T09:00:00Z"),
    ] + [(f"Theme {i:02d}", "example", f"Sample description {i}", ["sample"], i * 7, f"2026-0{1 + i % 9}-1{i % 9}T00:00:00Z")
         for i in range(1, 30)]
]
platform.catalog_file.write_text(json.dumps(sample))
theme_root = home / "theme" / "chrome"
theme_root.mkdir(parents=True)
(theme_root / "userChrome.css").write_text("/* sample */")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from firefox_theme_installer import ASSETS_DIR  # noqa: E402
from firefox_theme_installer.core.catalog import Theme  # noqa: E402
from firefox_theme_installer.core.downloader import ThemeFiles  # noqa: E402
from firefox_theme_installer.core.i18n import Translator  # noqa: E402
from firefox_theme_installer.core.settings import Settings  # noqa: E402
from firefox_theme_installer.ui import style  # noqa: E402
from firefox_theme_installer.ui.app import MainWindow  # noqa: E402
from firefox_theme_installer.ui.context import AppContext  # noqa: E402
from firefox_theme_installer.ui.dialogs.theme_detail import ThemeDetailDialog  # noqa: E402
from firefox_theme_installer.ui.dialogs.theme_picker import ThemePickerDialog  # noqa: E402

app = QApplication(sys.argv)


def fake_screenshot(accent: str) -> bytes:
    """A made-up browser window, so the details dialog has pictures offline."""
    from PySide6.QtCore import QBuffer, QIODevice, QRectF
    from PySide6.QtGui import QColor, QImage, QPainter

    img = QImage(1280, 720, QImage.Format_RGB32)
    img.fill(QColor("#1E1A24"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.fillRect(0, 0, 1280, 56, QColor(accent))
    for i in range(4):
        p.setBrush(QColor(255, 255, 255, 230 if i == 0 else 70))
        p.setPen(QColor(0, 0, 0, 0))
        p.drawRoundedRect(QRectF(16 + i * 190, 10, 176, 36), 10, 10)
    p.fillRect(0, 56, 1280, 52, QColor("#2C2735"))
    p.setBrush(QColor("#3A3445"))
    p.drawRoundedRect(QRectF(200, 66, 880, 32), 16, 16)
    p.setBrush(QColor(accent).darker(150))
    p.drawRoundedRect(QRectF(40, 160, 1200, 520), 18, 18)
    p.end()
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


import hashlib  # noqa: E402

platform.image_cache_dir.mkdir(parents=True, exist_ok=True)
for k, accent in ((1, "#B8379A"), (2, "#F08D27")):
    url = f"https://firefoxcss-store.github.io/assets/img/themes/realfire-{k}.png"
    (platform.image_cache_dir / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".img")).write_bytes(fake_screenshot(accent))
app.setStyle("Fusion")
style.set_mode(MODE)
app.setPalette(style.palette())
app.setStyleSheet(style.stylesheet(ASSETS_DIR))
ctx = AppContext(platform, Settings(platform.settings_file), Translator(LANG))
win = MainWindow(ctx)
win.resize(*SIZE)
win.show()


def settle(ms=400):
    end = QTimer()
    end.setSingleShot(True)
    end.start(ms)
    while end.isActive():
        app.processEvents()


def grab(widget, name):
    settle()
    widget.grab().save(str(OUT / f"{name}.png"))
    print("saved", OUT / f"{name}.png")


grab(win, "home")
theme = Theme("RealFire", "https://github.com/Hakanbaban53/RealFire", "A red theme", None, ["dark"])
home_page = win.pages["home"]
home_page.set_theme(theme)
home_page._done(ThemeFiles("userChrome.css", theme_root))
grab(win, "home_theme_ready")
home_page.set_theme(Theme("Broken-Theme", "https://github.com/example/broken", "A theme whose download fails", None, []))
home_page._failed("Could not download the theme. https://github.com/example/broken/archive/HEAD.zip: 404 Client Error: Not Found")
grab(win, "home_error")
home_page.set_theme(theme)
home_page._done(ThemeFiles("userChrome.css", theme_root))

picker = ThemePickerDialog(ctx, win)
if SIZE[0] < 900:
    picker.resize(560, 600)
picker.show()
settle(800)
picker.table.selectRow(0)
grab(picker, "theme_picker")
picker._toggle_custom(True)
picker.custom_url.setText("https://github.com/user/my-theme")
grab(picker, "theme_picker_custom")
picker.close()

from firefox_theme_installer.core.catalog import ThemeCatalog  # noqa: E402

detail = ThemeDetailDialog(ctx, ThemeCatalog.from_json(sample).get("RealFire"), win)
if SIZE[0] < 900:
    detail.resize(460, detail.height())
detail.show()
grab(detail, "theme_detail")
detail.close()

from firefox_theme_installer.ui.widgets import MessageDialog  # noqa: E402

msg = MessageDialog(ctx, win, ctx.tr("dialog.exit_title"), ctx.tr("dialog.exit_text"), "question",
                    buttons=[(False, ctx.tr("dialog.no"), "secondary"), (True, ctx.tr("dialog.yes"), "danger")])
msg.show()
grab(msg, "exit_dialog")
msg.close()

win.show_page("install", theme=theme, files=ThemeFiles("userChrome.css", theme_root))
settle(600)
grab(win, "install")
win.pages["install"].inputs.edit_box.setChecked(True)
win.pages["install"].inputs.app_edit.setText("/no/such/folder")
win.pages["install"].inputs.csl_box.setChecked(True)
grab(win, "install_invalid")
win.pages["install"].inputs.app_edit.clear()
win.pages["install"].inputs.csl_box.setChecked(False)
win.show_page("remove")
settle(600)
grab(win, "remove")
win.show_page("status", mode="install", theme=theme, files=ThemeFiles("userChrome.css", theme_root),
              profile=ff / "abcd.default-release", app_dir=None, use_csl=False)
settle(1500)
grab(win, "status")
win.show_page("settings")
settle(800)
grab(win, "settings")
scroll = win.pages["settings"].findChild(__import__("PySide6.QtWidgets", fromlist=["QScrollArea"]).QScrollArea)
scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
grab(win, "settings_bottom")
win.quit_without_asking()
