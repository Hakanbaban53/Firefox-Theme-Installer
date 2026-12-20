# PyInstaller spec. Normally run through tools/build.py, which picks the mode:
#
#   FTI_BUNDLE=onedir  pyinstaller packaging/pyinstaller.spec   (default)
#       a folder: dist/Firefox-Theme-Installer/ (+ the .app bundle on macOS).
#       Used by the Windows installer, the .deb, the AppImage and the macOS dmg/zip.
#   FTI_BUNDLE=onefile pyinstaller packaging/pyinstaller.spec
#       one file: dist/Firefox-Theme-Installer(.exe). Used by the Windows portable zip.
import os
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent  # noqa: F821  (SPECPATH is set by PyInstaller)
PKG = ROOT / "src" / "firefox_theme_installer"
NAME = "Firefox-Theme-Installer"
MODE = os.environ.get("FTI_BUNDLE", "onedir")
VERSION = re.search(r'__version__ = "([^"]+)"', (PKG / "__init__.py").read_text()).group(1)

datas = [
    (str(PKG / "assets"), "firefox_theme_installer/assets"),
    (str(PKG / "i18n"), "firefox_theme_installer/i18n"),
    (str(PKG / "data"), "firefox_theme_installer/data"),
]

# Only the Qt modules the app uses, to keep the build small.
excludes = [
    "tkinter", "cryptography", "OpenSSL",  # optional extras of urllib3 that requests doesn't need "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml",
    "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtPdf", "PySide6.QtBluetooth", "PySide6.QtSql",
]

a = Analysis(  # noqa: F821
    [str(ROOT / "run.py")],
    pathex=[str(ROOT / "src")],
    datas=datas,
    excludes=excludes,
    noarchive=False,
)
# Qt files the app never loads. PyInstaller pulls them in through plugins
# (QML/Quick via the virtual keyboard, Pdf via its image plugin, EGLFS for
# embedded screens). Dropping them saves about 40 MB. Of Qt's own
# translations only the ones for the app's languages stay (context menus,
# file dialogs).
UNUSED_QT = re.compile(
    r"(qt6?(qml|quick|pdf|virtualkeyboard|eglfs)|qpdf|qeglfs|qvnc|qlinuxfb|qminimalegl|"
    r"translations[/\\](?!qtbase_(tr|zh_cn)\.qm$))",
    re.IGNORECASE,
)


def keep(entry):
    dest = entry[0].replace("\\", "/")
    return not ("PySide6" in dest or "Qt" in dest) or not UNUSED_QT.search(dest)


a.binaries = [b for b in a.binaries if keep(b)]
a.datas = [d for d in a.datas if keep(d)]

pyz = PYZ(a.pure)  # noqa: F821

icon = None
version_file = None
if sys.platform == "win32":
    icon = str(PKG / "assets" / "app-icon.ico")
    # File properties on Windows (Details tab): name, version, company
    from PyInstaller.utils.win32 import versioninfo as vi

    nums = tuple(int(x) for x in re.findall(r"\d+", VERSION)[:3]) + (0,)
    strings = [
        vi.StringStruct("CompanyName", "Hakan İSMAİL"),
        vi.StringStruct("FileDescription", "Firefox Theme Installer"),
        vi.StringStruct("FileVersion", VERSION),
        vi.StringStruct("ProductName", "Firefox Theme Installer"),
        vi.StringStruct("ProductVersion", VERSION),
        vi.StringStruct("OriginalFilename", NAME + ".exe"),
    ]
    version_file = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=nums, prodvers=nums),
        kids=[vi.StringFileInfo([vi.StringTable("040904B0", strings)]), vi.VarFileInfo([vi.VarStruct("Translation", [1033, 1200])])],
    )

if MODE == "onefile":
    exe = EXE(  # noqa: F821
        pyz, a.scripts, a.binaries, a.datas,
        name=NAME, console=False, icon=icon, version=version_file, upx=False,
    )
else:
    exe = EXE(  # noqa: F821
        pyz, a.scripts, [],
        exclude_binaries=True,
        name=NAME, console=False, icon=icon, version=version_file, upx=False,
    )
    coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)  # noqa: F821
    if sys.platform == "darwin":
        app = BUNDLE(  # noqa: F821
            coll,
            name="Firefox Theme Installer.app",
            icon=str(PKG / "assets" / "app-icon.icns"),
            bundle_identifier="io.github.hakanbaban53.FirefoxThemeInstaller",
            version=VERSION,
            info_plist={
                "CFBundleShortVersionString": VERSION,
                "NSHighResolutionCapable": True,
                "LSMinimumSystemVersion": "11.0",
                # lets "Open With" offer the app for theme zips
                "CFBundleDocumentTypes": [{
                    "CFBundleTypeName": "Theme package",
                    "CFBundleTypeRole": "Viewer",
                    "LSHandlerRank": "Alternate",
                    "LSItemContentTypes": ["public.zip-archive"],
                }],
            },
        )
