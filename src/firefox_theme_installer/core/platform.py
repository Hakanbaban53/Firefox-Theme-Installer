"""Operating system detection and the well-known Firefox locations per OS."""

from __future__ import annotations

import os
import platform as _platform
import shutil
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from .. import APP_NAME

APP_DIR_NAME = APP_NAME
PORTABLE_DIR_NAME = "portable-data"


@dataclass(frozen=True)
class PlatformInfo:
    key: str  # "windows" | "macos" | "linux"
    display_name: str
    color: str
    icon: str
    cache_dir: Path
    preview_dir: Path
    firefox_data_dirs: list[Path] = field(default_factory=list)
    app_dir_candidates: list[Path] = field(default_factory=list)

    portable: bool = False  # data kept in a folder next to the app

    @property
    def themes_dir(self) -> Path:
        return self.cache_dir / "themes"

    @property
    def autoconfig_dir(self) -> Path:
        return self.cache_dir / "fx-autoconfig"

    @property
    def catalog_file(self) -> Path:
        return self.cache_dir / "data" / "themes.json"

    @property
    def image_cache_dir(self) -> Path:
        return self.cache_dir / "image_cache"

    @property
    def settings_file(self) -> Path:
        return self.cache_dir / "settings.json"


def detect_os(system: str | None = None) -> str:
    name = system if system is not None else _platform.system()
    if name == "Windows":
        return "windows"
    if name == "Darwin":
        return "macos"
    return "linux"


def portable_dir(env: Mapping[str, str], executable: str, frozen: bool) -> Path | None:
    """Folder for settings and downloads when the app runs in portable mode.

    FTI_DATA_DIR always wins. A built app (not a source checkout) is portable
    when a folder named "portable-data" sits next to it: next to the .exe, the
    AppImage file, or the .app bundle. The Windows portable zip ships that
    folder, so unzipping it anywhere (a USB stick) keeps everything together.
    """
    if env.get("FTI_DATA_DIR"):
        return Path(env["FTI_DATA_DIR"])
    if not frozen:
        return None
    exe = Path(executable)
    if env.get("APPIMAGE"):
        base = Path(env["APPIMAGE"]).parent
    elif len(exe.parents) > 3 and exe.parents[1].name == "Contents" and exe.parents[2].suffix == ".app":
        base = exe.parents[3]  # Foo.app/Contents/MacOS/foo -> folder holding Foo.app
    else:
        base = exe.parent
    folder = base / PORTABLE_DIR_NAME
    return folder if folder.is_dir() else None


def get_platform(
    os_key: str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | None = None,
    data_dir: Path | None = None,
) -> PlatformInfo:
    """Build the PlatformInfo for an OS. env/home can be injected for tests.

    data_dir replaces the per-user cache folder (portable mode)."""
    info = _platform_info(os_key, env, home)
    if data_dir is not None:
        info = replace(info, cache_dir=Path(data_dir), portable=True)
    return info


def _platform_info(os_key, env, home) -> PlatformInfo:
    key = os_key or detect_os()
    env = os.environ if env is None else env
    home = Path(home) if home is not None else Path.home()
    tmp = Path(tempfile.gettempdir())

    if key == "windows":
        appdata = Path(env.get("APPDATA", home / "AppData" / "Roaming"))
        local = Path(env.get("LOCALAPPDATA", home / "AppData" / "Local"))
        program_files = [
            Path(env.get("ProgramFiles", r"C:\Program Files")),
            Path(env.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
        ]
        return PlatformInfo(
            key="windows",
            display_name="Windows",
            color="#357EC7",
            icon="windows.png",
            cache_dir=local / APP_DIR_NAME,
            preview_dir=Path(env.get("TEMP", tmp)) / "firefox_theme_preview",
            firefox_data_dirs=[appdata / "Mozilla" / "Firefox"],
            app_dir_candidates=[p / "Mozilla Firefox" for p in program_files]
            + [local / "Mozilla Firefox"],
        )

    if key == "macos":
        return PlatformInfo(
            key="macos",
            display_name="macOS",
            color="#000000",
            icon="macos.png",
            cache_dir=home / "Library" / "Caches" / APP_DIR_NAME,
            preview_dir=tmp / "firefox_theme_preview",
            firefox_data_dirs=[home / "Library" / "Application Support" / "Firefox"],
            # autoconfig files (config.js, defaults/pref) live in Resources.
            app_dir_candidates=[
                Path("/Applications/Firefox.app/Contents/Resources"),
                home / "Applications" / "Firefox.app" / "Contents" / "Resources",
            ],
        )

    xdg_cache = Path(env.get("XDG_CACHE_HOME") or home / ".cache")
    xdg_config = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
    return PlatformInfo(
        key="linux",
        display_name="Linux",
        color="#F06F27",
        icon="linux.png",
        cache_dir=xdg_cache / APP_DIR_NAME,
        preview_dir=tmp / "firefox_theme_preview",
        firefox_data_dirs=[
            home / ".mozilla" / "firefox",
            xdg_config / "mozilla" / "firefox",  # newer Firefox builds use XDG
            home / "snap" / "firefox" / "common" / ".mozilla" / "firefox",
            home / ".var" / "app" / "org.mozilla.firefox" / ".mozilla" / "firefox",
        ],
        app_dir_candidates=[
            Path("/usr/lib/firefox"),
            Path("/usr/lib64/firefox"),
            Path("/opt/firefox"),
            Path("/usr/lib/firefox-esr"),
            Path("/usr/local/lib/firefox"),
        ],
    )


def find_app_dir(info: PlatformInfo) -> Path:
    """First existing Firefox install folder, else the first candidate."""
    for candidate in info.app_dir_candidates:
        if candidate.is_dir():
            return candidate
    if info.key == "linux":
        exe = shutil.which("firefox")
        if exe:
            real = Path(exe).resolve()
            if real.parent.name.startswith("firefox"):
                return real.parent
    return info.app_dir_candidates[0]


def find_firefox_executable(info: PlatformInfo, app_dir: Path | None) -> str | None:
    """Path of the Firefox binary to start for a preview."""
    if app_dir:
        app_dir = Path(app_dir)
        if info.key == "windows":
            exe = app_dir / "firefox.exe"
        elif info.key == "macos":
            exe = app_dir.parent / "MacOS" / "firefox"
        else:
            exe = app_dir / "firefox"
        if exe.is_file():
            return str(exe)
    return shutil.which("firefox")
