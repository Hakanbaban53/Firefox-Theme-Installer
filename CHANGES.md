# 3.0.1: Backups, ARM builds

## ARM builds
- Linux ARM64 (`..._arm64.deb`, `...-Linux-aarch64-Portable.tar.gz`) and
  Windows on ARM (`...-Windows-ARM64-Setup.exe`, `...-Windows-ARM64-Portable.zip`),
  built on GitHub's ARM runners next to the x64 builds. The x64 file names
  stay as they were. The ARM Linux build needs glibc 2.39 or newer (Ubuntu
  24.04, Debian 13), because PySide6's ARM wheels do.

## Theme backups
- New Backups window (from the current theme card on the home, install and
  remove pages): every `chrome.backup-<date>` folder of the profile, newest
  first, with the theme's name, date and size.
  - Restore puts a backup back. The theme in use is kept as a new backup
    first, so a restore can always be undone. When the backup remembers the
    prefs its theme needed (installs from this version on), user.js gets
    those again.
  - Keep (pin) a backup so the "Backups to keep" limit never deletes it.
  - Back up the current theme by hand, for example before editing it.
  - Open a backup's folder, or delete it.
- Removing a theme can keep it as a backup (on by default when backups are
  on in Settings), so it can be put back later. It used to be deleted.
- Two backups made within the same second no longer clash.

## Other
- The home page says when FirefoxCSS-Store lists a newer version of the
  installed theme than the one you downloaded, and one click picks it for a
  fresh download. It uses the theme list saved by your last store visit, so
  it needs no extra network access.
- The install and remove pages and the Backups window say when Firefox has
  the profile open: Firefox reads the theme only when it starts, so it needs
  a restart to show the change. (Read from Firefox's own lock, never changed.)
- `packaging/pyinstaller.spec` is gone; nothing used it since the Nuitka switch.

# 3.0.0: PySide6 rewrite

The UI moved from customtkinter to PySide6 (Qt). The theme logic moved out
of the pages into `core/`, which has no Qt imports and is covered by tests.
Same pages, same flow, same colors and images.

## Bugs fixed

Theme list and downloads
- The theme list URL (`FirefoxCSS-Store .../main/docs/themes.json`) returns
  404 now, so the picker always showed "No themes available". The store
  publishes a generated `https://firefoxcss-store.github.io/themes.json` with
  a new format (`repository`, `screenshots`). Both formats are read; the old
  URL stays as a fallback; an old cached list is used when offline.
- A failed list download returned `{}`, which was then read as an empty
  theme list with no error. It now shows the error and a Retry button.
- Theme zips: GitHub repos were assumed to use `master` and every other host
  `main`, so many themes failed to download. It now tries the default branch,
  then `main`, then `master`. Links with a trailing `/`, `.git` or `/tree/...`
  work. A failed download no longer leaves a broken zip that blocks retries.
- The custom URL check was a substring test, so `https://evil.com/github.com/a/b`
  was accepted. It now checks the host. Zip extraction refuses paths that
  escape the target folder.

Install and remove
- Reinstalling ran `cp -r src dst` into an existing folder, which nested
  folders (`chrome/icons/icons`).
- A new theme was copied on top of the old `chrome` folder, mixing two themes.
  The old folder is now kept as `chrome.backup-<date>`.
- Install copied RealFire's `user.js` over the profile's `user.js` for every
  theme, and Remove deleted `user.js` entirely, including the user's own prefs.
  Now only a marked block is added and later removed.
- macOS: the file helper got `"macOS"` but checked for `"darwin"`, so it ran
  Windows `copy`/`xcopy` commands. The profile path was `/Library/...` instead
  of `~/Library/...`, and the program folder pointed at the binary.
- Windows admin copy used `Start-Process` without `-Wait`, so the app reported
  done before the copy ran. Windows `os.access` ignores folder permissions, so
  Program Files steps are now detected by a real write test. Linux only
  treated `/usr` as protected (missed `/opt`).
- The status page always said "successful", even when a step failed or the
  password prompt was cancelled. Admin steps now run first, so a cancelled
  prompt changes nothing.
- The success dialog said "RealFire successfully installed" for any theme.

Profiles
- The profile regex needed `Default=` on the first line after `[Install...]`
  and returned `None` otherwise, which crashed the Install and Remove pages
  (`path.join(None, "chrome")`). profiles.ini is now parsed properly, with the
  `Default=1` profile as a fallback, and the XDG, Snap and Flatpak Firefox
  folders are checked too.

Preview
- `firefox -CreateProfile` added a `temp_theme_profile` entry to profiles.ini
  on every preview. The preview now starts Firefox on a plain temporary folder.
- Preview with the Custom Script Loader deleted the fx-autoconfig files from
  the program folder afterwards, even if the user had installed them. It now
  only removes files it added.

UI
- tkinter widgets were changed from worker threads, which tkinter doesn't
  support. Background work now reports back through Qt signals.
- "Clean Install" stopped working after the first download (its variable was
  replaced). The invalid-field counter was shared between the Install and
  Remove pages.
- Changing the language needed a restart, and the dialog's OK button quit the
  app. The language now switches right away.

Project
- `test/requirements.txt` listed `custom-tkinter` and `tkinter`, which aren't
  pip packages (`customtkinter` is the real name).
- The release workflow only accepted `V1.2.3` tags, so `VL`/`VW`/`VM` tags
  failed; there was no macOS build; `--add-data` paths only worked when the
  checkout folder was named `Firefox-Theme-Installer`; and it used retired
  actions (`create-release`, `upload-release-asset`, AppImageKit's appimagetool).
- `locale.getdefaultlocale()` is deprecated; the language is read from the
  environment instead.

## New design
- Dark theme with rounded cards, one orange-to-purple accent taken from the
  old header image, and more space between elements.
- All UI icons are SVG line icons (`ui/icons.py`), tinted at runtime and sharp
  on high-DPI screens. The 16 old PNG button icons and the spinner GIF are gone.
- Sidebar shows the original artwork darkened, the app name, a 3-step
  progress guide (Choose a theme, Check folders, Apply) and the language menu.
- Pill switches instead of checkboxes, a painted spinner, a segmented
  Store / Custom Theme switch in the picker, a cropped screenshot in the
  details dialog, a log console on the status page, and custom message dialogs.
- Folder fields show a green or red mark and an error banner when a path is
  wrong. Pages fade and slide in.
- The home page also shows which theme is installed now.

## New features

Theme export and import
- The current theme card (home and "Check folders") has an export button. It
  saves the installed theme as a zip: the `chrome` folder, the prefs the app
  added to `user.js`, and a small manifest with the theme's name and link.
- Import (under Select Theme) takes such a zip or a plain zip of a theme
  repository, then installs it like a downloaded theme. Dropping a zip on the
  window or opening one with the app does the same.
- Imports use the same safe unpacking as downloads and refuse zips from a newer
  version of the app.

Settings page (side panel)
- Appearance: System, Light or Dark. System follows the OS and switches with it.
  The whole UI has a light palette now; the side panel stays dark in both.
- Language moved here from the side panel.
- Installing: back up the old `chrome` folder or not, how many backups to keep
  (All, 10, 5, 3, 1; older ones are deleted), Custom Script Loader on by
  default, ask before closing.
- Data: size of downloaded themes and screenshots with a Clear button (refused
  while a download or install runs), refresh the theme list, open the log
  folder.
- About: version, check GitHub for a newer release, project page, report a
  problem.

Other additions
- The installed-theme card has a button that opens the profile's `chrome` folder.
- The window remembers its size.
- Command line: `THEME.zip` to import, `--version`, `--smoke-test`.

GitHub
- `ci.yml`: ruff, tests on Linux/Windows/macOS × Python 3.10/3.13, coverage on
  3.12, wheel contents check. `build.yml` reuses it before building and starts
  each built app once before releasing it.
- Dependabot for pip and GitHub Actions, a pull request template, ruff config
  in `pyproject.toml`, optional pre-commit hooks.

Fixes found along the way
- Clicking a page button during the slide animation could rebuild the window on
  the page it was leaving.
- Small background jobs (cache size, update check) no longer block switching
  the language or the look; their results are dropped if the page was rebuilt.
- Selected rows in the theme list kept white text, unreadable in light mode.

## Theme list, preview and small windows

- The theme list sorts like the store's own gallery: Latest shared, Recently
  updated, Most starred, Name. The table has Stars and Updated columns,
  clicking a header sorts by it (again to flip), and the choice is remembered.
  Themes whose repository the store couldn't reach are marked.
- Theme details show every screenshot (arrows or Left/Right), the author with
  a link, stars, the last update, and links to the repository, the store page
  and the homepage.
- Credits: the theme list names FirefoxCSS-Store, each theme says it belongs
  to its author, and Settings has a Credits card (FirefoxCSS-Store,
  fx-autoconfig by MrOtherGuy).
- Preview: starting a preview closes the app's earlier preview first, and the
  button becomes Close Preview while one is open. Quitting the app closes it
  too. Only Firefox processes started on the app's own preview profile are
  touched, never the user's other Firefox windows. The preview profile is kept
  until that Firefox has really closed (launchers that return at once used to
  lose it).
- Page changes no longer draw two pages over each other: the old page fades
  out before the new one appears, and a click during the animation finishes
  it cleanly.
- The first step says what it does: Download Theme (with a percentage or the
  size so far), then Next. Installing happens on the last step, now called
  Install. Steps: Choose and download, Check folders, Install.
- New app icon in the app's orange and purple (original artwork, SVG, PNG,
  ICO and ICNS) in place of the Firefox logo.
- Small windows: the window can shrink to 720 x 560. Below 1000 px wide the
  side panel becomes an icon strip, cards stack and margins shrink; the theme
  list hides columns and stacks its filters; screenshots keep 16:9.

## Downloads and builds

- Every system now gets an installer and a portable build: Windows Setup.exe
  (Inno Setup) and a portable zip, macOS dmg and zipped app, Linux .deb and
  portable tar.gz. Arch Linux gets a package built with makepkg from the source
  release, plus a ready AUR PKGBUILD and .SRCINFO.
- Portable mode: a `portable-data` folder next to the app keeps settings and
  downloads there. The Windows portable zip ships with it.
- `tools/build.py` builds all of it, locally or in CI, and starts each build
  once before packaging it. The release workflow attaches everything plus
  `SHA256SUMS.txt` and a "which file do I need" table, and stops if the tag
  doesn't match the app version.
- One program file instead of a folder: the builds are compiled with Nuitka
  (`--mode=onefile`; one `.app` on macOS), and the installers and portable
  downloads all carry that one file. The Windows installer installs just the
  `.exe`, the .deb just `/usr/bin/firefox-theme-installer`. The program
  unpacks itself once per version into the user's cache and reuses it, and
  removes older versions' copies after an update. PyInstaller and the
  AppImage are gone.
- The builds leave out the Qt parts the app never loads (QML, Quick, PDF,
  embedded-screen and printing plugins, most Qt translations). On Linux the
  program is 37 MB (the PyInstaller one-file build was 63 MB, the folder
  build 154 MB) and starts as fast as the folder build did.
- Qt's own texts (copy/paste menus, file dialogs) now follow the app language.
- Windows .exe files carry version details, and the macOS app offers itself
  in "Open With" for zip files.

## Code organization

- `ui/widgets.py` became the `ui/widgets/` package (basics, controls, dialogs,
  folder inputs); `ui/app.py` was split into `shell.py` (page stack, side
  panel) and `appearance.py` (light/dark, round popups).
- Saved settings moved from `core/i18n.py` to `core/settings.py`. Settings
  are now written to a temp file and swapped in, so a crash can't leave half
  a file, and a `true` saved where a number belongs is ignored.
- The long constructors of the theme picker, the home page and the settings
  page are split into one method per part.
- Tests are grouped by subject: `tests/core/` (one file per module) and
  `tests/ui/`, with shared fixtures in `conftest.py` and `helpers.py`.
- Packaging files moved to `packaging/`. Asking for admin rights now reports
  a clear error when PowerShell or osascript can't be started.

## Review pass

Bugs fixed
- An empty search in the theme picker said "No themes available, check your
  internet connection". It now says no themes match the search.
- The program folder was checked even when nothing is written there, and not
  checked when the Custom Script Loader needs it (a Snap or Flatpak Firefox has
  no such folder, so the install would have created one). It's now required
  only with the Custom Script Loader on, with a clear message.
- A failed copy no longer carries on: the old executor kept going and wrote
  user.js and the theme record for a half-copied theme.
- Admin steps broke on a temp path with an apostrophe (PowerShell) or a quote
  (AppleScript). Both are escaped now.
- `pip install .` left out the SVG assets folder.
- An empty cached theme list was used for 3 days instead of being refreshed.
- Tag filtering was case-sensitive.
- Preview copied the theme before checking that Firefox exists.
- Removing from a profile with nothing installed said "Removal is successful";
  it now says there was nothing to remove. The status page title also says
  "Removal Status" for removals.

UI details
- A profile button next to the profile field lists every profile from
  profiles.ini (release, XDG, Snap, Flatpak), with the default marked.
- Changing the language keeps the theme you picked and its downloaded files.
- Download errors show the reason under the message, selectable for bug reports.
- Long store descriptions are cut to two lines on the home card (full text on hover).
- The theme list loads once per session; reopening the picker is instant, and
  a refresh button forces a new download. Enter selects the highlighted theme.
- Keyboard focus is visible on buttons and switches, but a mouse click no
  longer leaves a focus border behind. Icon-only buttons have accessible names.
- Menus, completer popups and Qt's own dialogs follow the dark theme.
- After a successful install, all three steps in the sidebar are ticked.
- Folder errors name the folder ("Profile folder: folder not found") instead
  of "1 entries is invalid".

Code
- The script-loader manifest is cached for 3 days instead of downloaded on
  every theme download.
- The write-permission probe runs once per folder, not once per file.
- Repository clutter (`.git`, `.github`, `.DS_Store`...) is no longer copied
  into the profile. When two folders have userChrome.css at the same depth, a
  folder named `chrome` wins.
- Errors from background work and file steps go to `app.log` in the cache
  folder (rotated at 512 KB), handy for bug reports.
- The version lives in one place (`__init__.py`); pyproject reads it.
- Unused strings and helpers removed; a test checks every string the code uses
  exists in the translations.

## Other changes
- Translations: one JSON per language instead of 11; missing keys fall back
  to English; tests check every language has every key and placeholder.
- Browse buttons next to the folder fields.
- Remove page: a checkbox for also removing the Custom Script Loader files
  (on by default, like before).
- Theme picker: tag filter has an "All tags" entry, search also matches
  descriptions, and it shows the theme count.
