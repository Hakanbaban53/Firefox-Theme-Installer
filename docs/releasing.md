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
   | `Firefox-Theme-Installer-<v>-Windows-Setup.exe` | Inno Setup installer (per user or for everyone) |
   | `Firefox-Theme-Installer-<v>-Windows-Portable.zip` | one `.exe` + `portable-data/` folder |
   | `Firefox-Theme-Installer-<v>-macOS-arm64.dmg` / `.zip` | the `.app`, as a disk image and zipped |
   | `firefox-theme-installer_<v>_amd64.deb` | installs to `/opt`, adds a menu entry |
   | `Firefox-Theme-Installer-<v>-Linux-x86_64.AppImage` | portable Linux build |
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

## Building locally

`python tools/build.py all` builds what the workflow builds for the system you
are on, into `dist/release/`. `python tools/build.py arch` needs `makepkg`
(on Arch, as a normal user). Off Arch, `--nodeps` skips the dependency check.

## Not signed

The Windows and macOS builds are not code-signed, so SmartScreen and
Gatekeeper ask before the first start (macOS: right-click > Open). Signing
needs a paid certificate (Windows) and an Apple Developer account (macOS);
both can be added to `tools/build.py` later.
