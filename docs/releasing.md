# Releasing

1. Set the new version in `src/firefox_theme_installer/__init__.py`
   (`__version__ = "3.1.0"`) and in the `<releases>` list of
   `packaging/linux/io.github.hakanbaban53.FirefoxThemeInstaller.metainfo.xml`.
   Add a section to `CHANGES.md`.
2. Commit, then tag with the same version and push the tag:

   ```bash
   git tag V3.1.0          # VL3.1.0 / VW3.1.0 / VM3.1.0 build only Linux / Windows / macOS
   git push origin V3.1.0
   ```

   The build stops if the tag and `__version__` don't match. The commit
   message's first line becomes the release title text.
3. The "Build and Release" workflow tests, builds and creates the GitHub
   release with:

   | File | What it is |
   |---|---|
   | `Firefox-Theme-Installer-<v>-Windows-Setup.exe` | Inno Setup installer (per user or for everyone), installs the one `.exe` |
   | `Firefox-Theme-Installer-<v>-Windows-Portable.zip` | the one `.exe` + `portable-data/` folder |
   | `...-Windows-ARM64-Setup.exe` / `...-Windows-ARM64-Portable.zip` | the same for Windows on ARM |
   | `Firefox-Theme-Installer-<v>-macOS-arm64.dmg` / `.zip` | the `.app`, as a disk image and zipped |
   | `firefox-theme-installer_<v>_amd64.deb` | the one program as `/usr/bin/firefox-theme-installer`, plus a menu entry |
   | `Firefox-Theme-Installer-<v>-Linux-x86_64-Portable.tar.gz` | the one program + `portable-data/` folder |
   | `firefox-theme-installer_<v>_arm64.deb`, `...-Linux-aarch64-Portable.tar.gz` | the same for ARM64 Linux (glibc 2.39+) |
   | `firefox-theme-installer-<v>-1-any.pkg.tar.zst` | Arch package (uses the system's pyside6) |
   | `firefox_theme_installer-<v>.tar.gz`, `.whl` | Python source release and wheel |
   | `aur-PKGBUILD`, `aur-SRCINFO` | ready for the AUR, checksum filled in |
   | `SHA256SUMS.txt` | checksums of everything above |

   A run started by hand from the Actions tab builds the same files as
   workflow artifacts, without a release.

## AUR

The workflow doesn't push to the AUR (that needs your AUR SSH key). After a
release:

```bash
git clone ssh://aur@aur.archlinux.org/firefox-theme-installer.git
cd firefox-theme-installer
curl -L -o PKGBUILD  https://github.com/Hakanbaban53/Firefox-Theme-Installer/releases/download/V3.1.0/aur-PKGBUILD
curl -L -o .SRCINFO  https://github.com/Hakanbaban53/Firefox-Theme-Installer/releases/download/V3.1.0/aur-SRCINFO
git add PKGBUILD .SRCINFO && git commit -m "3.1.0" && git push
```

The PKGBUILD downloads the source release from the `V<version>` tag, so it only
works for tags in that form (not `VL...`).

## How the builds work

[Nuitka](https://nuitka.net) turns the Python code into C and compiles it,
then packs the program, Python and the Qt parts the app uses into **one
file** (`--mode=onefile`). On macOS it makes one `.app` bundle instead
(`--mode=app-dist`), which Finder already shows as a single item. Every
download for a system carries that same program; the installers only add
the menu entry, shortcuts and an uninstaller.

The single file unpacks itself on its first start into the user's cache,
`<cache>/Firefox Theme Installer/app-<version>` (`~/.cache` on Linux,
`%LOCALAPPDATA%` on Windows), and later starts reuse that folder, checking
each file against the build. After an update the app deletes the folders of
older versions; the Windows uninstaller deletes them too.

Nuitka compiles for the CPU it runs on, so each architecture gets its own
runner: `ubuntu-22.04` and `ubuntu-24.04-arm` for Linux, `windows-latest`
and `windows-11-arm` for Windows (`build.yml`, the `plan` job). The ARM Linux
build needs Ubuntu 24.04 because PySide6's ARM wheels need glibc 2.39, so it
runs on Linux systems at least that new. The x86_64 one is built on 22.04 and
runs on older systems too.

The Arch package is the exception: it runs on the system's Python and
`pyside6` packages, which is what Arch users expect and keeps it a few
hundred KB.

Settings in `tools/build.py`: `NO_QT_PLUGINS` / `NO_DLLS` leave out Qt parts
the app never loads (Nuitka then warns that those files are missing, which is
expected), `QT_LANGS` picks which of Qt's own translations go in.

## Building locally

`python tools/build.py all` builds what the workflow builds for the system you
are on, into `dist/release/`. It needs `requirements-dev.txt` and a C
compiler: gcc or clang on Linux, Xcode's command line tools on macOS, Visual
Studio's C++ build tools on Windows (Nuitka can also download MinGW for you).
The first build takes a few minutes. `python tools/build.py program smoke`
only compiles the program and starts it once.

`python tools/build.py arch` needs `makepkg` (on Arch, as a normal user). Off
Arch, `--nodeps` skips the dependency check.

## Not signed

The Windows and macOS builds are not code-signed, so SmartScreen and
Gatekeeper ask before the first start (macOS: right-click > Open). Some
antivirus programs are wary of unsigned single-file programs in general;
signing is the real fix for that too. Signing
needs a paid certificate (Windows) and an Apple Developer account (macOS);
both can be added to `tools/build.py` later.
