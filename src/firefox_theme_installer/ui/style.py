"""Design tokens and the Qt style sheet, in a dark and a light version.

Dark surfaces (or light ones), rounded cards, one orange-to-purple accent
(the gradient from the original header image) and tinted SVG line icons.
Widgets read colors from `T` when they are built; switching modes rebuilds
the window, so nothing keeps an old color.
"""

from types import SimpleNamespace

ORANGE = "#F08D27"
PURPLE = "#9747FF"
MAGENTA = "#B8379A"

DARK = dict(
    BG="#17141C", SURFACE="#221E29", SURFACE_2="#2C2735", SURFACE_3="#37313F", BORDER="#3A3445",
    BORDER_HOVER="#4C4558", PRESSED="#2A2531", DISABLED_BG="#211D27", DISABLED_BORDER="#2E2936",
    INPUT_DISABLED="#1F1B25", ALT_ROW="#26222D", HANDLE="#4A4356",
    TEXT="#F3F0F7", MUTED="#A39BAF", FAINT="#6E6578",
    SUCCESS="#34D399", DANGER="#F87171", WARNING="#FBBF24",
    ACCENT_TEXT="#D7C2FF", TAG_BG="rgba(151,71,255,0.16)", TAG_BORDER="rgba(151,71,255,0.4)",
    DANGER_BG="rgba(248,113,113,0.12)", DANGER_BORDER="rgba(248,113,113,0.45)", DANGER_HOVER="rgba(248,113,113,0.24)",
    WARNING_BG="rgba(251,191,36,0.10)", WARNING_BORDER="rgba(251,191,36,0.40)",
    SELECTION="rgba(151,71,255,0.35)", SPINNER_TRACK="rgba(255,255,255,0.11)", TOGGLE_OFF="#2C2735", TOGGLE_OFF_DISABLED="#4B3A66",
    KNOB_DISABLED="#8C8496", LINK="#C9A7FF", SHADOW=110,
    CONSOLE="#0F0D13", CONSOLE_TEXT="#CFC8DA",
)
LIGHT = dict(
    BG="#F5F3F8", SURFACE="#FFFFFF", SURFACE_2="#F1EEF5", SURFACE_3="#E7E2EE", BORDER="#E2DCEA",
    BORDER_HOVER="#CFC6DB", PRESSED="#E2DCEA", DISABLED_BG="#F3F1F6", DISABLED_BORDER="#E8E4EE",
    INPUT_DISABLED="#F6F4F8", ALT_ROW="#FAF8FC", HANDLE="#CFC6DB",
    TEXT="#1E1A24", MUTED="#6B6378", FAINT="#9C95A8",
    SUCCESS="#059669", DANGER="#DC2626", WARNING="#B45309",
    ACCENT_TEXT="#6D28D9", TAG_BG="rgba(151,71,255,0.10)", TAG_BORDER="rgba(151,71,255,0.35)",
    DANGER_BG="rgba(220,38,38,0.08)", DANGER_BORDER="rgba(220,38,38,0.35)", DANGER_HOVER="rgba(220,38,38,0.16)",
    WARNING_BG="rgba(180,83,9,0.08)", WARNING_BORDER="rgba(180,83,9,0.35)",
    SELECTION="rgba(151,71,255,0.18)", SPINNER_TRACK="rgba(0,0,0,0.08)", TOGGLE_OFF="#DCD5E5", TOGGLE_OFF_DISABLED="#D9CDEB",
    KNOB_DISABLED="#FFFFFF", LINK="#6D28D9", SHADOW=35,
    CONSOLE="#1E1A24", CONSOLE_TEXT="#E6E1EC",  # the log stays dark in light mode
)
THEMES = {"dark": DARK, "light": LIGHT}

T = SimpleNamespace(MODE="dark", ORANGE=ORANGE, PURPLE=PURPLE, MAGENTA=MAGENTA, **DARK)


def set_mode(mode: str) -> None:
    """mode is 'dark' or 'light' (system is resolved by the caller)."""
    mode = mode if mode in THEMES else "dark"
    T.MODE = mode
    for key, value in THEMES[mode].items():
        setattr(T, key, value)


GRADIENT = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ORANGE}, stop:0.55 {MAGENTA}, stop:1 #7A2BD6)"
GRADIENT_HOVER = "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F59E45, stop:0.55 #C94BAB, stop:1 #8B41E0)"

TEMPLATE = """
* {{ outline: none; }}
QWidget {{ color: {TEXT}; font-size: 14px; }}
QMainWindow, QDialog, QWidget#Content, QWidget#Page {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QToolTip {{ color: {TEXT}; background: {SURFACE_2}; border: 1px solid {BORDER}; padding: 6px; border-radius: 6px; }}

/* typography */
QLabel#Title {{ font-size: 26px; font-weight: 700; }}
QLabel#Subtitle {{ color: {MUTED}; font-size: 14px; }}
QLabel#CardTitle {{ font-size: 16px; font-weight: 600; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#Faint {{ color: {FAINT}; font-size: 12px; }}
QLabel#Eyebrow {{ color: {MUTED}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
QLabel#ThemeName {{ font-size: 20px; font-weight: 700; }}
QLabel#StateText {{ font-size: 15px; font-weight: 600; }}
QLabel#BigState {{ font-size: 22px; font-weight: 700; }}

/* surfaces */
QFrame#Card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 16px; }}
QFrame#Divider {{ background: {BORDER}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#Banner {{ background: {DANGER_BG}; border: 1px solid {DANGER_BORDER}; border-radius: 10px; }}
QFrame#Banner QLabel {{ color: {DANGER}; font-weight: 600; }}
QFrame#Notice {{ background: {WARNING_BG}; border: 1px solid {WARNING_BORDER}; border-radius: 10px; }}
QFrame#Notice QLabel {{ color: {WARNING}; font-weight: 600; }}
QFrame#BackupRow {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#Chip {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 15px; }}
QFrame#IconTile {{ background: {GRADIENT}; border-radius: 14px; border: none; }}
QFrame#IconTileMuted {{ background: {SURFACE_2}; border-radius: 12px; border: 1px solid {BORDER}; }}
QLabel#Tag {{ background: {TAG_BG}; color: {ACCENT_TEXT}; border: 1px solid {TAG_BORDER};
             border-radius: 11px; padding: 3px 10px; font-size: 12px; font-weight: 600; }}
QWidget#BottomBar {{ border-top: 1px solid {BORDER}; }}

/* buttons */
QPushButton {{
    background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER};
    border-radius: 10px; padding: 9px 16px; font-weight: 600;
}}
QPushButton:hover {{ background: {SURFACE_3}; border-color: {BORDER_HOVER}; }}
QPushButton:focus {{ border: 1px solid {ORANGE}; }}
QPushButton:pressed {{ background: {PRESSED}; }}
QPushButton:disabled {{ color: {FAINT}; background: {DISABLED_BG}; border-color: {DISABLED_BORDER}; }}
QPushButton[kind="primary"] {{ background: {GRADIENT}; border: none; color: white; padding: 10px 20px; }}
QPushButton[kind="primary"]:hover {{ background: {GRADIENT_HOVER}; }}
QPushButton[kind="primary"]:focus {{ border: 1px solid white; }}
QPushButton[kind="primary"]:disabled {{ background: {DISABLED_BORDER}; color: {FAINT}; }}
QPushButton[kind="danger"] {{ background: {DANGER_BG}; color: {DANGER}; border: 1px solid {DANGER_BORDER}; }}
QPushButton[kind="danger"]:hover {{ background: {DANGER_HOVER}; }}
QPushButton[kind="danger"]:disabled {{ background: {DISABLED_BG}; color: {FAINT}; border-color: {DISABLED_BORDER}; }}
QPushButton[kind="ghost"] {{ background: transparent; border: 1px solid transparent; color: {MUTED}; }}
QPushButton[kind="ghost"]:hover {{ background: {SURFACE_2}; color: {TEXT}; }}
QPushButton[kind="icon"] {{ padding: 8px; border-radius: 10px; }}
QPushButton[kind="link"] {{ background: transparent; border: none; color: {LINK}; padding: 2px 0; font-weight: 600; }}
QPushButton[kind="link"]:hover {{ text-decoration: underline; }}
QPushButton[kind="segment"] {{ background: transparent; border: none; border-radius: 8px; padding: 7px 14px; color: {MUTED}; }}
QPushButton[kind="segment"]:checked {{ background: {SURFACE_3}; color: {TEXT}; }}
QFrame#Segmented {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 11px; }}

/* inputs */
QLineEdit {{
    background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 10px;
    padding: 8px 10px; selection-background-color: {PURPLE};
}}
QLineEdit:focus {{ border: 1px solid {PURPLE}; }}
QLineEdit:disabled {{ color: {MUTED}; background: {INPUT_DISABLED}; }}
QLineEdit[state="valid"] {{ border: 1px solid {SUCCESS}; }}
QLineEdit[state="invalid"] {{ border: 1px solid {DANGER}; }}
QComboBox {{
    background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 10px;
    padding: 7px 10px; min-width: 120px;
}}
QComboBox:hover {{ border-color: {BORDER_HOVER}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url(%ASSETS%/ui/chevron-down.svg); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 10px;
    selection-background-color: {SELECTION}; selection-color: {TEXT}; padding: 4px; outline: 0;
}}
QComboBox QAbstractItemView::item {{ padding: 7px 10px; border-radius: 6px; }}
QComboBox QAbstractItemView::item:selected {{ background: {SELECTION}; color: {TEXT}; }}
QComboBox QLineEdit {{ border: none; background: transparent; padding: 0; }}
QCheckBox {{ spacing: 10px; }}

/* progress */
QProgressBar {{ background: {SURFACE_2}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar::chunk {{ background: {GRADIENT}; border-radius: 4px; }}

/* log, text */
QPlainTextEdit#Console {{
    background: {CONSOLE}; color: {CONSOLE_TEXT}; border: none; border-bottom-left-radius: 16px;
    border-bottom-right-radius: 16px; padding: 10px 14px;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", Consolas, Menlo, monospace; font-size: 12px;
}}
QTextBrowser {{ background: transparent; border: none; color: {MUTED}; font-size: 14px; }}

/* menus and completer popups */
QMenu {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 14px; border-radius: 6px; color: {TEXT}; }}
QMenu::item:selected {{ background: {SELECTION}; }}
QAbstractItemView {{
    background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER};
    selection-background-color: {PURPLE}; selection-color: white;
}}

/* table: the rounded border lives on the frame around it. Qt doesn't clip a
   table's header and rows to its own border-radius, so the table itself is
   square, borderless and inset a few pixels inside the rounded frame. */
QFrame#TableFrame {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; }}
QTableWidget {{
    background: transparent; alternate-background-color: {ALT_ROW}; color: {TEXT};
    border: none; gridline-color: transparent;
    selection-background-color: {SELECTION}; selection-color: {TEXT};
}}
QTableWidget::item {{ padding: 6px 10px; border: none; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{
    background: transparent; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER};
    padding: 10px; font-size: 12px; font-weight: 700;
}}
QTableCornerButton::section {{ background: transparent; border: none; }}

/* scrollbars */
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {HANDLE}; border-radius: 3px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: {HANDLE}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* sidebar */
QLabel#AppName {{ font-size: 17px; font-weight: 700; color: white; }}
QLabel#AppTag {{ color: rgba(255,255,255,0.65); font-size: 12px; }}
QPushButton#SideButton {{
    background: rgba(23,20,28,0.55); color: #E8E3EE; border: 1px solid rgba(255,255,255,0.14);
    border-radius: 10px; padding: 9px 12px; text-align: left;
}}
QPushButton#SideButton:hover {{ background: rgba(55,49,63,0.85); }}
QPushButton#SideButton:checked {{ background: rgba(151,71,255,0.35); border-color: rgba(151,71,255,0.7); color: white; }}
"""


def palette():
    """A palette for the few places the style sheet doesn't reach
    (text cursors, Qt's own file dialog on some Linux setups)."""
    from PySide6.QtGui import QColor, QPalette

    pal = QPalette()
    for role, color in (
        (QPalette.Window, T.BG), (QPalette.WindowText, T.TEXT), (QPalette.Base, T.SURFACE_2),
        (QPalette.AlternateBase, T.SURFACE), (QPalette.Text, T.TEXT), (QPalette.Button, T.SURFACE_2),
        (QPalette.ButtonText, T.TEXT), (QPalette.Highlight, PURPLE), (QPalette.HighlightedText, "#FFFFFF"),
        (QPalette.ToolTipBase, T.SURFACE_2), (QPalette.ToolTipText, T.TEXT), (QPalette.PlaceholderText, T.FAINT),
        (QPalette.Link, T.LINK),
    ):
        pal.setColor(role, QColor(color))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(T.FAINT))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(T.FAINT))
    return pal


def stylesheet(assets_dir) -> str:
    values = dict(vars(T))
    values.update(GRADIENT=GRADIENT, GRADIENT_HOVER=GRADIENT_HOVER)
    css = TEMPLATE.format(**values)
    return css.replace("%ASSETS%", str(assets_dir).replace("\\", "/"))
