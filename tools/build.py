"""Build the release files for the system this runs on.

    python tools/build.py all          everything for this OS (what CI runs)
    python tools/build.py appimage     one target; several can be listed
    python tools/build.py --list       show the targets

What each OS gets (two ways to run it on each):

    Linux    .deb (installs to /opt, adds a menu entry)   + AppImage (portable)
             Arch package (built with makepkg from the source release)
    Windows  Setup.exe (Inno Setup installer)              + portable zip
    macOS    .dmg (drag to Applications)                   + zipped .app

Release files land in dist/release/. Needs: requirements-dev.txt, plus
appimagetool (downloaded if missing), dpkg-deb, makepkg, Inno Setup's iscc
or hdiutil depending on the target.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "firefox_theme_installer"
PACKAGING = ROOT / "packaging"
DIST = ROOT / "dist"
RELEASE = DIST / "release"
BUILD = ROOT / "build"

NAME = "Firefox-Theme-Installer"  # PyInstaller output name
APP_ID = "firefox-theme-installer"  # command, desktop file and icon name
METAINFO = "io.github.hakanbaban53.FirefoxThemeInstaller.metainfo.xml"
APPIMAGETOOL_URL = "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-{arch}.AppImage"
# system libraries Qt's X11/Wayland plugins load (the rest is bundled)
DEB_DEPENDS = ", ".join([
    "libegl1", "libgl1", "libfontconfig1", "libdbus-1-3", "libxkbcommon0", "libxkbcommon-x11-0",
    "libxcb-cursor0", "libxcb-icccm4", "libxcb-image0", "libxcb-keysyms1", "libxcb-render-util0",
    "libxcb-xkb1", "libxcb-shape0", "libxcb-randr0",
])


def version() -> str:
    return re.search(r'__version__ = "([^"]+)"', (PKG / "__init__.py").read_text()).group(1)


def machine() -> str:
    m = platform.machine().lower()
    return {"amd64": "x86_64", "arm64": "aarch64"}.get(m, m)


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


# PyInstaller ---------------------------------------------------------------------
def pyinstaller(mode: str) -> Path:
    """Build once per mode and reuse it for every target that needs it."""
    out = DIST / mode
    target = out / (NAME + (".exe" if sys.platform == "win32" else "")) if mode == "onefile" else out / NAME
    if target.exists():
        return target
    env = dict(os.environ, FTI_BUNDLE=mode)
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", out, "--workpath", BUILD / f"pyinstaller-{mode}",
         PACKAGING / "pyinstaller.spec"], env=env)
    return target


def mac_app() -> Path:
    pyinstaller("onedir")
    return DIST / "onedir" / "Firefox Theme Installer.app"


def smoke() -> None:
    """Start each built app once with --smoke-test; it must quit with code 0."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", FTI_DATA_DIR=str(BUILD / "smoke-data"))
    exes = []
    if (DIST / "onedir" / NAME).is_dir():
        exe = DIST / "onedir" / NAME / (NAME + (".exe" if sys.platform == "win32" else ""))
        exes.append(exe)
    onefile = DIST / "onefile" / (NAME + (".exe" if sys.platform == "win32" else ""))
    if onefile.exists():
        exes.append(onefile)
    if not exes:
        sys.exit("Nothing built yet to smoke-test.")
    for exe in exes:
        # a windowed .exe has no console, so wait on the process itself
        proc = subprocess.run([str(exe), "--smoke-test"], env=env, timeout=120, check=False)
        print(f"smoke test {exe.name}: exit {proc.returncode}", flush=True)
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


def appimage() -> Path:
    app = pyinstaller("onedir")
    appdir = fresh(BUILD / "AppDir")
    usr = appdir / "usr"
    shutil.copytree(app, usr / "lib" / APP_ID)
    install_desktop_files(appdir, usr)
    shutil.copy(PACKAGING / "linux" / f"{APP_ID}.desktop", appdir)
    shutil.copy(PKG / "assets" / "app-icon.png", appdir / f"{APP_ID}.png")
    shutil.copy(PKG / "assets" / "app-icon.png", appdir / ".DirIcon")
    apprun = appdir / "AppRun"
    apprun.write_text(
        "#!/bin/sh\n"
        'HERE="$(dirname "$(readlink -f "$0")")"\n'
        f'exec "$HERE/usr/lib/{APP_ID}/{NAME}" "$@"\n'
    )
    apprun.chmod(0o755)
    tool = appimagetool()
    out = release_path(f"{NAME}-{version()}-Linux-{machine()}.AppImage")
    env = dict(os.environ, ARCH=machine(), APPIMAGE_EXTRACT_AND_RUN="1")  # works without FUSE (CI, containers)
    run([tool, "--no-appstream", appdir, out], env=env)
    return out


def appimagetool() -> Path:
    if os.environ.get("APPIMAGETOOL"):
        return Path(os.environ["APPIMAGETOOL"])
    found = shutil.which("appimagetool")
    if found:
        return Path(found)
    tool = BUILD / "tools" / f"appimagetool-{machine()}.AppImage"
    if not tool.exists():
        tool.parent.mkdir(parents=True, exist_ok=True)
        url = APPIMAGETOOL_URL.format(arch=machine())
        print("downloading", url, flush=True)
        urllib.request.urlretrieve(url, tool)  # noqa: S310 (fixed https URL)
        tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    return tool


def deb() -> Path:
    app = pyinstaller("onedir")
    root = fresh(BUILD / "deb")
    opt = root / "opt" / APP_ID
    shutil.copytree(app, opt)
    usr = root / "usr"
    (usr / "bin").mkdir(parents=True)
    (usr / "bin" / APP_ID).symlink_to(f"/opt/{APP_ID}/{NAME}")
    install_desktop_files(root, usr)
    doc = usr / "share" / "doc" / APP_ID
    doc.mkdir(parents=True)
    shutil.copy(ROOT / "LICENSE", doc / "copyright")
    for path in root.rglob("*"):  # dpkg wants plain 755/644 permissions
        if path.is_symlink():
            continue
        executable = path.is_dir() or os.access(path, os.X_OK) or path.name == NAME
        path.chmod(0o755 if executable else 0o644)
    size_kb = sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink()) // 1024
    debian = root / "DEBIAN"
    debian.mkdir()
    (debian / "control").write_text(
        f"Package: {APP_ID}\n"
        f"Version: {version()}\n"
        "Section: utils\n"
        "Priority: optional\n"
        "Architecture: amd64\n"
        f"Depends: {DEB_DEPENDS}\n"
        "Recommends: firefox | firefox-esr, policykit-1 | pkexec\n"
        f"Installed-Size: {size_kb}\n"
        "Maintainer: Hakan İSMAİL <https://github.com/Hakanbaban53>\n"
        "Homepage: https://github.com/Hakanbaban53/Firefox-Theme-Installer\n"
        "Description: Install, preview and remove userChrome.css themes for Firefox\n"
        " Browse the FirefoxCSS-Store catalog or use a theme repository link,\n"
        " preview a theme in a throwaway profile and install it into Firefox.\n"
    )
    out = release_path(f"{APP_ID}_{version()}_amd64.deb")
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
    app = pyinstaller("onedir")
    name = f"{NAME}-{version()}-Windows-Setup"
    RELEASE.mkdir(parents=True, exist_ok=True)
    run([iscc(), f"/DAppVersion={version()}", f"/DSourceDir={app}", f"/DOutputDir={RELEASE}",
         f"/DOutputName={name}", PACKAGING / "windows" / "installer.iss"])
    return RELEASE / f"{name}.exe"


def windows_portable() -> Path:
    exe = pyinstaller("onefile")
    out = release_path(f"{NAME}-{version()}-Windows-Portable.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        folder = f"{NAME}-{version()}"
        zf.write(exe, f"{folder}/{exe.name}")
        zf.write(PACKAGING / "windows" / "portable-data-README.txt", f"{folder}/portable-data/README.txt")
        zf.write(ROOT / "LICENSE", f"{folder}/LICENSE.txt")
    return out


# macOS -----------------------------------------------------------------------------
def macos_dmg() -> Path:
    app = mac_app()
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
    app = mac_app()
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
    "onedir": lambda a: pyinstaller("onedir"),
    "onefile": lambda a: pyinstaller("onefile"),
    "smoke": lambda a: smoke(),
    "appimage": lambda a: appimage(),
    "deb": lambda a: deb(),
    "python": lambda a: python_dists(),
    "arch": lambda a: arch(nodeps=a.nodeps),
    "windows-setup": lambda a: windows_setup(),
    "windows-portable": lambda a: windows_portable(),
    "macos-dmg": lambda a: macos_dmg(),
    "macos-zip": lambda a: macos_zip(),
    "checksums": lambda a: checksums(),
}
ALL = {
    "linux": ["onedir", "smoke", "deb", "appimage"],
    "win32": ["onedir", "onefile", "smoke", "windows-setup", "windows-portable"],
    "darwin": ["onedir", "smoke", "macos-dmg", "macos-zip"],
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
