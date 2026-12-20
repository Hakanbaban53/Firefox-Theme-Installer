import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def env(tmp_path, qapp):
    from firefox_theme_installer.core.i18n import Translator
    from firefox_theme_installer.core.platform import get_platform
    from firefox_theme_installer.core.settings import Settings
    from firefox_theme_installer.ui.app import MainWindow
    from firefox_theme_installer.ui.context import AppContext

    platform = get_platform("linux", env={"XDG_CACHE_HOME": str(tmp_path / "cache")}, home=tmp_path)
    ff = tmp_path / ".mozilla" / "firefox"
    profile = ff / "p.default"
    profile.mkdir(parents=True)
    (ff / "profiles.ini").write_text("[InstallA]\nDefault=p.default\n")
    platform.catalog_file.parent.mkdir(parents=True)
    platform.catalog_file.write_text(json.dumps(
        [{"title": f"T{i}", "repository": f"https://github.com/a/t{i}", "tags": ["x"]} for i in range(20)]))
    theme_dir = tmp_path / "theme"
    theme_dir.mkdir()
    (theme_dir / "userChrome.css").write_text("/* hi */")
    ctx = AppContext(platform, Settings(platform.settings_file), Translator("en"))
    win = MainWindow(ctx)
    win.show()
    yield qapp, ctx, win, profile, theme_dir
    win.quit_without_asking()
