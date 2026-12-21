"""Build the release files for the system this runs on.

    python tools/build.py all          everything for this OS (what CI runs)
    python tools/build.py deb          one target; several can be listed
    python tools/build.py --list       show the targets

The app is compiled with Nuitka into one program file (on macOS one .app
bundle), so nothing sits next to it. On its first start the program unpacks
itself into the user's cache (<cache>/Firefox Theme Installer/app-<version>)
and later starts reuse that copy. The installers and the portable downloads
carry the same program:

    Linux    .deb (puts the one program in /usr/bin, adds a menu entry)
             + portable tar.gz (the program + a portable-data folder)
             Arch package (built with makepkg from the source release; uses
             the system's Python and PySide6, so it stays small)
    Windows  Setup.exe (Inno Setup, installs the one .exe) + portable zip
    macOS    .dmg (drag to Applications)                   + zipped .app

Linux and Windows builds are made for the CPU of the machine that runs this:
x86_64 or ARM64 (aarch64). Nuitka can't cross-compile, so CI builds each on
its own runner.

Release files land in dist/release/. Needs: requirements-dev.txt (Nuitka) and
a C compiler (gcc or clang; MSVC on Windows), plus dpkg-deb, makepkg, Inno
Setup's iscc or hdiutil depending on the target.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

# Windows consoles default to a legacy code page (cp1252 on GitHub's runners),
# so printing or reading text with characters like "İ" fails. Re-run in
# Python's UTF-8 mode, which makes stdout, open() and read_text() use UTF-8,
# and pass it on to Nuitka and the other tools started from here.
if not sys.flags.utf8_mode:
    os.environ["PYTHONUTF8"] = "1"
    if __name__ == "__main__":
        sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))
os.environ["PYTHONIOENCODING"] = "utf-8"
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "firefox_theme_installer"
PACKAGING = ROOT / "packaging"
DIST = ROOT / "dist"
RELEASE = DIST / "release"
BUILD = ROOT / "build"

NAME = "Firefox-Theme-Installer"  # program file name
APP_ID = "firefox-theme-installer"  # command, desktop file and icon name
METAINFO = "io.github.hakanbaban53.FirefoxThemeInstaller.metainfo.xml"
MAC_APP = "Firefox Theme Installer.app"
BUNDLE_ID = "io.github.hakanbaban53.FirefoxThemeInstaller"
EXE = ".exe" if sys.platform == "win32" else ""
# system libraries Qt's X11/Wayland plugins load (the rest is bundled)
DEB_DEPENDS = ", ".join([
    "libegl1", "libgl1", "libfontconfig1", "libdbus-1-3", "libxkbcommon0", "libxkbcommon-x11-0",
    "libxcb-cursor0", "libxcb-icccm4", "libxcb-image0", "libxcb-keysyms1", "libxcb-render-util0",
    "libxcb-xkb1", "libxcb-shape0", "libxcb-randr0",
])


def version() -> str:
    return re.search(r'__version__ = "([^"]+)"', (PKG / "__init__.py").read_text()).group(1)


def machine() -> str:
    """x86_64 or aarch64 (64-bit Intel/AMD or ARM), whatever the OS calls it."""
    m = platform.machine().lower()
    return {"amd64": "x86_64", "arm64": "aarch64"}.get(m, m)


def deb_arch() -> str:
    return {"x86_64": "amd64", "aarch64": "arm64"}.get(machine(), machine())


def windows_arch() -> str:
    """Part of the Windows file names: none for x64 (the names stay as they
    were), '-ARM64' for Windows on ARM."""
    return "-ARM64" if machine() == "aarch64" else ""


def run(cmd: list, **kwargs) -> None:
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kwargs)


def fresh(path: Path) -> Path:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path


def release_path(name: str) -> Path:
    RELEASE.mkdir(parents=True, exist_ok=True)
    return RELEASE / name


# Nuitka ----------------------------------------------------------------------------
# Qt parts the app never loads. The PySide6 plugin picks Qt's "sensible" plugins;
# these are for embedded screens, printing, network TLS and PDF thumbnails.
NO_QT_PLUGINS = ["egldeviceintegrations", "printsupport", "tls"]
# Nuitka then warns that these "expected" files are missing; that is this list working.
NO_DLLS = ["*qpdf*", "*Qt6Pdf*", "*Qt6EglF*", "*qeglfs*", "*qlinuxfb*", "*qminimalegl*", "*qvnc*",
           "*qvkkhrdisplay*", "*qtga*", "*qwbmp*"]
QT_LANGS = ["tr", "zh_CN"]  # Qt's own texts (menus, file dialogs) for the app's languages


def qt_translation_files() -> list:
    """Qt's own qtbase_<lang>.qm files for QT_LANGS.

    The folder differs per wheel (PySide6/Qt/translations on Linux and macOS,
    PySide6/translations on Windows), so ask Qt where it is and fall back to
    both known places. A missing file is skipped with a warning: the app then
    shows Qt's own texts in English, which is not worth failing a release for.
    """
    import PySide6

    base = Path(PySide6.__file__).parent
    folders = []
    try:
        from PySide6.QtCore import QLibraryInfo

        folders.append(Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)))
    except Exception:  # noqa: BLE001 - only a hint, the fallbacks follow
        pass
    folders += [base / "Qt" / "translations", base / "translations"]
    found = []
    for lang in QT_LANGS:
        name = f"qtbase_{lang}.qm"
        path = next((f / name for f in folders if (f / name).is_file()), None)
        if path is None:
            print(f"warning: {name} not found in {', '.join(map(str, folders))}; skipped", flush=True)
            continue
        found.append((path, name))
    return found


def nuitka_args(mode: str, out: Path) -> list:
    v = version()
    nums = ".".join((re.findall(r"\d+", v) + ["0", "0", "0"])[:4])
    args = [
        sys.executable, "-m", "nuitka", f"--mode={mode}",
        "--enable-plugin=pyside6",
        "--include-package-data=firefox_theme_installer",
        # optional extras of urllib3 that requests doesn't need
        "--nofollow-import-to=cryptography", "--nofollow-import-to=OpenSSL",
        f"--noinclude-qt-plugins={','.join(NO_QT_PLUGINS)}",
        *(f"--noinclude-dlls={p}" for p in NO_DLLS),
        *(f"--include-data-files={path}=firefox_theme_installer/qt-translations/{name}"
          for path, name in qt_translation_files()),
        f"--output-dir={out}", f"--output-filename={NAME}{EXE}",
        "--company-name=Hakan İSMAİL", "--product-name=Firefox Theme Installer",
        f"--file-version={nums}", f"--product-version={nums}",
        "--file-description=Firefox Theme Installer", "--copyright=MIT License, Hakan İSMAİL",
        "--assume-yes-for-downloads", f"--report={out / 'nuitka-report.xml'}",
    ]
    if mode == "onefile":
        # unpack once per version into the user's cache and reuse it (fast later starts);
        # the app removes the folders of older versions itself
        args.append("--onefile-tempdir-spec={CACHE_DIR}/Firefox Theme Installer/app-" + v)
    if sys.platform == "win32":
        args += ["--windows-console-mode=disable", f"--windows-icon-from-ico={PKG / 'assets' / 'app-icon.ico'}"]
    if sys.platform == "darwin":
        args += [f"--macos-app-icon={PKG / 'assets' / 'app-icon.icns'}", "--macos-app-name=Firefox Theme Installer",
                 f"--macos-app-version={v}", "--macos-app-mode=gui", "--macos-app-macos-min-version=11.0",
                 f"--macos-signed-app-name={BUNDLE_ID}"]
    return [*args, ROOT / "run.py"]


def nuitka(mode: str) -> Path:
    """Build once per mode and reuse it for every target that needs it.

    onefile: one program file (Linux, Windows). app-dist: the .app bundle (macOS)."""
    out = DIST / f"nuitka-{mode}"
    target = out / (MAC_APP if mode == "app-dist" else NAME + EXE)
    if target.exists():
        return target
    fresh(out)
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))  # run.py adds src/ at run time; Nuitka needs it now
    run(nuitka_args(mode, out), env=env)
    for work in out.glob("*.build"):  # Nuitka's C sources (--remove-output breaks --report)
        shutil.rmtree(work)
    for work in [*out.glob("*.onefile-build"), *(out.glob("*.dist") if mode == "onefile" else [])]:
        shutil.rmtree(work)
    if mode == "app-dist":
        built = next(out.glob("*.app"))
        built.rename(target)
        finish_mac_app(target)
    return target


def finish_mac_app(app: Path) -> None:
    """Info.plist entries Nuitka has no option for, then sign again (ad hoc)
    because editing the plist breaks the signature Apple Silicon requires."""
    plist_file = app / "Contents" / "Info.plist"
    with plist_file.open("rb") as f:
        info = plistlib.load(f)
    info.update({
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleShortVersionString": version(),
        "NSHighResolutionCapable": True,
        # lets "Open With" offer the app for theme zips
        "CFBundleDocumentTypes": [{
            "CFBundleTypeName": "Theme package",
            "CFBundleTypeRole": "Viewer",
            "LSHandlerRank": "Alternate",
            "LSItemContentTypes": ["public.zip-archive"],
        }],
    })
    with plist_file.open("wb") as f:
        plistlib.dump(info, f)
    run(["codesign", "--force", "--deep", "--sign", "-", app])


def program() -> Path:
    """The built program for this OS (the file inside the .app on macOS)."""
    if sys.platform == "darwin":
        app = nuitka("app-dist")
        with (app / "Contents" / "Info.plist").open("rb") as f:
            return app / "Contents" / "MacOS" / plistlib.load(f)["CFBundleExecutable"]
    return nuitka("onefile")


def smoke() -> None:
    """Start the built app once with --smoke-test; it must quit with code 0.
    The first start of the single-file program also unpacks it, so this runs
    it twice and prints both times."""
    import time

    exe = program()
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", FTI_DATA_DIR=str(BUILD / "smoke-data"))
    for attempt in ("first start", "second start"):
        began = time.monotonic()
        # a windowed .exe has no console, so wait on the process itself
        proc = subprocess.run([str(exe), "--smoke-test"], env=env, timeout=300, check=False)
        took = time.monotonic() - began - 1.5  # the smoke test keeps the window open 1.5 s
        print(f"smoke test {exe.name} ({attempt}): exit {proc.returncode}, started in {took:.1f} s", flush=True)
        if proc.returncode != 0:
            sys.exit(f"{exe} did not start cleanly")


# Linux -----------------------------------------------------------------------------
def install_desktop_files(root: Path, usr: Path) -> None:
    """Menu entry, icon and AppStream data under a usr/ tree."""
    linux = PACKAGING / "linux"
    (usr / "share" / "applications").mkdir(parents=True, exist_ok=True)
    shutil.copy(linux / f"{APP_ID}.desktop", usr / "share" / "applications")
    icons = usr / "share" / "icons" / "hicolor"
    (icons / "256x256" / "apps").mkdir(parents=True, exist_ok=True)
    (icons / "scalable" / "apps").mkdir(parents=True, exist_ok=True)
    shutil.copy(PKG / "assets" / "app-icon.png", icons / "256x256" / "apps" / f"{APP_ID}.png")
    shutil.copy(PKG / "assets" / "app-icon.svg", icons / "scalable" / "apps" / f"{APP_ID}.svg")
    (usr / "share" / "metainfo").mkdir(parents=True, exist_ok=True)
    shutil.copy(linux / METAINFO, usr / "share" / "metainfo")


def linux_portable() -> Path:
    """The program and a portable-data folder in a tar.gz (keeps the program
    executable, which a bare download wouldn't)."""
    exe = nuitka("onefile")
    out = release_path(f"{NAME}-{version()}-Linux-{machine()}-Portable.tar.gz")
    folder = f"{NAME}-{version()}"
    with tarfile.open(out, "w:gz") as tf:
        tf.add(exe, f"{folder}/{NAME}")
        tf.add(PACKAGING / "linux" / "portable-data-README.txt", f"{folder}/portable-data/README.txt")
        tf.add(ROOT / "LICENSE", f"{folder}/LICENSE")
    return out


def deb() -> Path:
    exe = nuitka("onefile")
    root = fresh(BUILD / "deb")
    usr = root / "usr"
    (usr / "bin").mkdir(parents=True)
    shutil.copy(exe, usr / "bin" / APP_ID)
    install_desktop_files(root, usr)
    doc = usr / "share" / "doc" / APP_ID
    doc.mkdir(parents=True)
    shutil.copy(ROOT / "LICENSE", doc / "copyright")
    for path in root.rglob("*"):  # dpkg wants plain 755/644 permissions
        if path.is_symlink():
            continue
        executable = path.is_dir() or path.parent.name == "bin"
        path.chmod(0o755 if executable else 0o644)
    size_kb = sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink()) // 1024
    debian = root / "DEBIAN"
    debian.mkdir()
    (debian / "control").write_text(
        f"Package: {APP_ID}\n"
        f"Version: {version()}\n"
        "Section: utils\n"
        "Priority: optional\n"
        f"Architecture: {deb_arch()}\n"
        f"Depends: {DEB_DEPENDS}\n"
        "Recommends: firefox | firefox-esr, policykit-1 | pkexec\n"
        f"Installed-Size: {size_kb}\n"
        "Maintainer: Hakan İSMAİL <https://github.com/Hakanbaban53>\n"
        "Homepage: https://github.com/Hakanbaban53/Firefox-Theme-Installer\n"
        "Description: Install, preview and remove userChrome.css themes for Firefox\n"
        " Browse the FirefoxCSS-Store catalog or use a theme repository link,\n"
        " preview a theme in a throwaway profile and install it into Firefox.\n"
    )
    out = release_path(f"{APP_ID}_{version()}_{deb_arch()}.deb")
    run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", root, out])
    return out


def python_dists() -> list[Path]:
    """Source release (the Arch package builds from it) and wheel."""
    out = fresh(BUILD / "python-dist")
    run([sys.executable, "-m", "build", "--outdir", out, ROOT])
    files = []
    for f in sorted(out.iterdir()):
        files.append(Path(shutil.copy(f, release_path(f.name))))
    return files


def arch(nodeps: bool = False) -> Path:
    """Build the Arch package with makepkg and write an AUR-ready PKGBUILD + .SRCINFO."""
    sdist = next((f for f in RELEASE.glob("firefox_theme_installer-*.tar.gz")), None) if RELEASE.exists() else None
    if sdist is None or version() not in sdist.name:
        sdist = next(f for f in python_dists() if f.name.endswith(".tar.gz"))
    work = fresh(BUILD / "arch")
    shutil.copy(sdist, work)
    template = (PACKAGING / "arch" / "PKGBUILD").read_text()
    checksum = hashlib.sha256(sdist.read_bytes()).hexdigest()
    pkgbuild = re.sub(r"^pkgver=.*$", f"pkgver={version()}", template, flags=re.M)
    pkgbuild = re.sub(r"^sha256sums=.*$", f"sha256sums=('{checksum}')", pkgbuild, flags=re.M)
    (work / "PKGBUILD").write_text(pkgbuild)
    flags = ["-f", "--noconfirm"] + (["--nodeps"] if nodeps else [])
    # makepkg finds the source file already in the folder and skips the download
    run(["makepkg", *flags], cwd=work, env=dict(os.environ, PKGDEST=str(work / "out")))
    built = next((work / "out").glob("*.pkg.tar.*"))
    out = Path(shutil.copy(built, release_path(built.name)))
    aur = RELEASE / "aur"
    aur.mkdir(parents=True, exist_ok=True)
    (aur / "PKGBUILD").write_text(pkgbuild)
    srcinfo = subprocess.run(["makepkg", "--printsrcinfo"], cwd=work, check=True, capture_output=True, text=True)
    (aur / ".SRCINFO").write_text(srcinfo.stdout)
    return out


# Windows ---------------------------------------------------------------------------
def iscc() -> str:
    for candidate in (os.environ.get("ISCC"), shutil.which("iscc"),
                      r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe"):
        if candidate and Path(candidate).exists():
            return candidate
    sys.exit("Inno Setup (iscc) not found. Install it (choco install innosetup) or set ISCC.")


def windows_setup() -> Path:
    exe = nuitka("onefile")
    name = f"{NAME}-{version()}-Windows{windows_arch()}-Setup"
    RELEASE.mkdir(parents=True, exist_ok=True)
    arch = "arm64" if machine() == "aarch64" else "x64compatible"
    run([iscc(), f"/DAppVersion={version()}", f"/DAppExePath={exe}", f"/DArch={arch}", f"/DOutputDir={RELEASE}",
         f"/DOutputName={name}", PACKAGING / "windows" / "installer.iss"])
    return RELEASE / f"{name}.exe"


def windows_portable() -> Path:
    exe = nuitka("onefile")
    out = release_path(f"{NAME}-{version()}-Windows{windows_arch()}-Portable.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        folder = f"{NAME}-{version()}"
        zf.write(exe, f"{folder}/{exe.name}")
        zf.write(PACKAGING / "windows" / "portable-data-README.txt", f"{folder}/portable-data/README.txt")
        zf.write(ROOT / "LICENSE", f"{folder}/LICENSE.txt")
    return out


# macOS -----------------------------------------------------------------------------
def macos_dmg() -> Path:
    app = nuitka("app-dist")
    stage = fresh(BUILD / "dmg")
    shutil.copytree(app, stage / app.name, symlinks=True)
    (stage / "Applications").symlink_to("/Applications")
    out = release_path(f"{NAME}-{version()}-macOS-{platform.machine()}.dmg")
    if out.exists():
        out.unlink()
    run(["hdiutil", "create", "-volname", "Firefox Theme Installer", "-srcfolder", stage,
         "-ov", "-format", "UDZO", out])
    return out


def macos_zip() -> Path:
    app = nuitka("app-dist")
    out = release_path(f"{NAME}-{version()}-macOS-{platform.machine()}.zip")
    run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", app, out])
    return out


# -----------------------------------------------------------------------------------
def checksums() -> Path:
    files = sorted(p for p in RELEASE.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt")
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(RELEASE).as_posix()}" for p in files]
    out = RELEASE / "SHA256SUMS.txt"
    out.write_text("\n".join(lines) + "\n")
    print(out.read_text())
    return out


TARGETS = {
    "program": lambda a: program(),
    "smoke": lambda a: smoke(),
    "deb": lambda a: deb(),
    "linux-portable": lambda a: linux_portable(),
    "python": lambda a: python_dists(),
    "arch": lambda a: arch(nodeps=a.nodeps),
    "windows-setup": lambda a: windows_setup(),
    "windows-portable": lambda a: windows_portable(),
    "macos-dmg": lambda a: macos_dmg(),
    "macos-zip": lambda a: macos_zip(),
    "checksums": lambda a: checksums(),
}
ALL = {
    "linux": ["program", "smoke", "deb", "linux-portable"],
    "win32": ["program", "smoke", "windows-setup", "windows-portable"],
    "darwin": ["program", "smoke", "macos-dmg", "macos-zip"],
}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("targets", nargs="*", help="targets to build, or 'all'")
    parser.add_argument("--list", action="store_true", help="list the targets")
    parser.add_argument("--nodeps", action="store_true", help="makepkg --nodeps (building the Arch package off Arch)")
    args = parser.parse_intermixed_args(argv)
    if args.list or not args.targets:
        print("targets:", ", ".join(TARGETS), "| all =", ", ".join(ALL.get(sys.platform, [])))
        return 0
    targets = []
    for t in args.targets:
        targets += ALL.get(sys.platform, []) if t == "all" else [t]
    unknown = [t for t in targets if t not in TARGETS]
    if unknown:
        parser.error(f"unknown target(s): {', '.join(unknown)}")
    for t in targets:
        print(f"\n== {t} ==", flush=True)
        TARGETS[t](args)
    if RELEASE.exists():
        print("\nrelease files:")
        for f in sorted(RELEASE.rglob("*")):
            if f.is_file():
                print(f"  {f.relative_to(RELEASE)}  ({f.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
