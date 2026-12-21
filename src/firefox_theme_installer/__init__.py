"""Firefox Theme Installer: install userChrome.css themes into Firefox profiles."""

from pathlib import Path

__version__ = "3.0.1"
APP_NAME = "Firefox Theme Installer"

PACKAGE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = PACKAGE_DIR / "assets"
I18N_DIR = PACKAGE_DIR / "i18n"
DATA_DIR = PACKAGE_DIR / "data"
