<h1 align="center">
  <img src="docs/screenshots/home.png" alt="Firefox Theme Installer" width="800"><br>
  Firefox Theme Installer
</h1>

<h4 align="center">Install, preview and remove Firefox userChrome.css themes. Written in Python with PySide6 (Qt).</h4>

## Key features

* Windows (x64 and ARM64), Linux (x86_64 and ARM64) and macOS
* Browse the [FirefoxCSS-Store](https://firefoxcss-store.github.io) catalog: search, tag filter, sorting, paging, screenshots
* Custom themes from GitHub, GitLab, Codeberg and git.gay URLs
* Preview a theme in a throwaway Firefox profile before installing
* Optional Custom Script Loader (fx-autoconfig) for themes that use `.uc.js` scripts
* Theme backups: every install (and, if you like, every removal) keeps the
  old `chrome` folder. The Backups window lists them with the theme's name,
  date and size, puts one back (the current theme becomes a backup, so you
  can switch back), backs up the current theme on demand, keeps chosen
  backups safe from the "Backups to keep" limit, and deletes the rest
* Tells you when the store has a newer version of your installed theme, and
  when Firefox has the profile open (it reads the theme only when it starts)
* Export the installed theme to a zip and import it again on another computer
  or profile. Drop a zip on the window, or open one with the app, to import it
* Settings page: light, dark or system look, language, backups of the old
  `chrome` folder (how many to keep), Custom Script Loader default, download
  cache size and cleanup, log folder, update check
* English, Türkçe, 简体中文 (switch live from Settings)

<p align="center">
  <img src="docs/screenshots/settings.png" alt="Settings, dark" width="400">
  <img src="docs/screenshots/light_home_theme_ready.png" alt="Home, light" width="400">
</p>

## Run from source

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Or install it as a package: `pip install .` then run `firefox-theme-installer`.

## Tests

```bash
pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen pytest      # Windows PowerShell: $env:QT_QPA_PLATFORM="offscreen"; pytest
```

The core tests need no network and no Firefox: downloads are faked and every
file operation happens in a temporary folder. The UI tests build the real
windows offscreen and drive an install, a removal, the settings and an
import end to end. 156 tests in total.

```bash
ruff check src tests tools            # lint, settings in pyproject.toml
pytest --cov                          # with coverage
```

To refresh the screenshots in `docs/screenshots` (dark) and `docs/screenshots/light`:

```bash
QT_QPA_PLATFORM=offscreen python tools/screenshots.py docs/screenshots en dark
QT_QPA_PLATFORM=offscreen python tools/screenshots.py docs/screenshots/light en light
```

## Command line

```
firefox-theme-installer                 start the app
firefox-theme-installer THEME.zip       start the app and import a theme zip
firefox-theme-installer --version       print the version
firefox-theme-installer --smoke-test    open the window, then quit (used by CI)
```

## Theme zips

An exported zip holds `manifest.json` (format, app version, theme name and
link), the `chrome/` folder and a `user.js` with only the prefs the app added.
Import also takes a plain zip of a theme repository: the folder with
`userChrome.css` is found the same way as for a download. Imports are unpacked
with the same limits as downloads (no paths outside the target, at most 20,000
files and 500 MB).

## Downloads

Every download is a single program file (on macOS a single `.app`), built
with Nuitka. There is a version to install and one that runs without
installing:

| System | Install it | Run it without installing |
|---|---|---|
| Windows | `Firefox-Theme-Installer-<version>-Windows-Setup.exe` | `...-Windows-Portable.zip` |
| macOS (Apple Silicon) | `...-macOS-arm64.dmg` | `...-macOS-arm64.zip` |
| Windows on ARM | `...-Windows-ARM64-Setup.exe` | `...-Windows-ARM64-Portable.zip` |
| Debian, Ubuntu, Mint | `firefox-theme-installer_<version>_amd64.deb` | `...-Linux-x86_64-Portable.tar.gz` |
| Linux on ARM64 (Ubuntu 24.04, Debian 13 or newer) | `firefox-theme-installer_<version>_arm64.deb` | `...-Linux-aarch64-Portable.tar.gz` |
| Arch, Manjaro | `firefox-theme-installer-<version>-1-any.pkg.tar.zst` or the AUR | the portable tar.gz |

**Portable mode:** when a folder named `portable-data` sits next to the app
(next to the program file or the `.app` bundle), settings, the theme list and
downloads are kept in it instead of the user's cache folder. The Windows and
Linux portable downloads come with that folder. Create it by hand for the
macOS app. `FTI_DATA_DIR=/some/folder` does the same for any
build.

## Build

```bash
pip install -r requirements-dev.txt
python tools/build.py all        # everything for this system, into dist/release/
python tools/build.py --list     # single targets: program, deb, linux-portable, arch, windows-setup, ...
```

| Target | Made from | Needs |
|---|---|---|
| `program` | Nuitka: one program file (`.app` on macOS) | a C compiler (gcc/clang, Xcode tools, MSVC) |
| `deb`, `linux-portable` | the program | `dpkg-deb` |
| `arch` | the source release (`python`) + `packaging/arch/PKGBUILD` | `makepkg`, run as a normal user |
| `windows-setup`, `windows-portable` | the program | Inno Setup 6 (`iscc`) |
| `macos-dmg`, `macos-zip` | the `.app` bundle | `hdiutil`, `ditto` (built in) |

The program is started twice with `--smoke-test` before it is packaged (its
first start unpacks it into the cache, the second reuses that). How to
publish a release, including the AUR: [docs/releasing.md](docs/releasing.md).

## GitHub workflows

* `ci.yml` runs on every push and pull request: ruff, then the tests on
  Linux, Windows and macOS with Python 3.10 and 3.13 (plus 3.12 with a
  coverage report), and a check that the wheel builds with all its icons and
  translations.
* `build.yml` runs on a tag (`V1.2.3` for every platform, `VL`/`VW`/`VM` for
  Linux, Windows or macOS only). It runs `ci.yml` first, then
  `tools/build.py all` on each system and makepkg in an Arch Linux container,
  and attaches every file from the table above, the AUR `PKGBUILD`/`.SRCINFO`
  and `SHA256SUMS.txt` to a GitHub release.
* Dependabot opens grouped update pull requests for Python packages (weekly)
  and GitHub Actions (monthly).
* `.pre-commit-config.yaml` runs ruff before each commit if you use pre-commit.

## How it works

1. The theme repository is downloaded as a zip into the cache folder (default
   branch first, then `main`, then `master`) and extracted.
2. The shallowest folder holding `userChrome.css` (or `userContent.css`) is
   the theme. Its contents are copied into `<profile>/chrome`. An existing
   `chrome` folder is kept as `chrome.backup-<date>` so two themes never mix.
3. `user.js` is not replaced. The prefs the theme needs (always
   `toolkit.legacyUserProfileCustomizations.stylesheets`, plus the theme's own
   `user.js` if it ships one) are added in a marked block. Removing the theme
   takes out only that block.
4. With the Custom Script Loader on, the fx-autoconfig files are copied into
   the Firefox program folder. That folder usually needs admin rights, so
   those steps run together in one prompt (pkexec, macOS password dialog or
   UAC).

Cache folder: `~/.cache/Firefox Theme Installer` (Linux),
`~/Library/Caches/Firefox Theme Installer` (macOS),
`%LOCALAPPDATA%\Firefox Theme Installer` (Windows).

## Project layout

```
src/firefox_theme_installer/
├── core/            UI-free logic (no Qt imports), fully tested
│   ├── platform.py      OS detection, Firefox and cache locations
│   ├── profiles.py      profiles.ini parsing, default profile
│   ├── catalog.py       theme list, search, tags, paging, custom URLs
│   ├── downloader.py    zip download, safe extraction, theme detection
│   ├── installer.py     install/remove plans, user.js merge, installed theme
│   ├── fileops.py       plan executor, one admin prompt for elevated steps
│   ├── preview.py       throwaway preview profile
│   ├── autoconfig.py    fx-autoconfig files
│   ├── images.py        screenshot cache
│   ├── archive.py       theme export and import (zip)
│   ├── cache.py         download cache size and cleanup
│   ├── updates.py       new-version check against GitHub releases
│   ├── logs.py          app.log
│   ├── settings.py      settings.json
│   └── i18n.py          translations
├── ui/              PySide6 front end
│   ├── app.py           main window, start-up, drag and drop
│   ├── shell.py         sliding page stack and the side panel
│   ├── appearance.py    light/dark/system, Qt's own translations, round popups
│   ├── style.py         colors (dark and light) and the style sheet
│   ├── actions.py       export, import, open folder
│   ├── context.py       shared state and background tasks
│   ├── icons.py         SVG icons
│   ├── pages/           home, install, remove, status, settings
│   ├── dialogs/         theme picker, theme details
│   └── widgets/         basics, controls (toggle, spinner), dialogs, folder inputs
├── i18n/            en.json, tr.json, zh_CN.json
├── assets/          images and icons
└── data/            bundled fx-autoconfig manifest
packaging/           Linux desktop entry + AppStream data,
                     Arch PKGBUILD, Windows Inno Setup script
tests/core/          pytest, one file per core module
tests/ui/            offscreen UI tests (flows, settings page, backups)
tools/build.py       builds the release files for this system
tools/screenshots.py offscreen screenshots
```

Adding a language: see [docs/language.md](docs/language.md).
What changed from the customtkinter version: [CHANGES.md](CHANGES.md).

## License

MIT, see [LICENSE](LICENSE).

<h3 align="center">Hakan İSMAİL ❤️‍🔥</h3>
