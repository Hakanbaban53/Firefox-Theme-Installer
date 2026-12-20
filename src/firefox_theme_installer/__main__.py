"""Command line entry point.

    firefox-theme-installer                 start the app
    firefox-theme-installer THEME.zip       start the app and import a theme zip
    firefox-theme-installer --version       print the version
    firefox-theme-installer --smoke-test    open the window, then quit (used by CI on the built binary)
"""

from __future__ import annotations

import sys


def parse_args(argv: list[str]) -> dict:
    """Pick out our own flags and leave the rest (Qt's own -style, -platform...) alone."""
    opts = {"version": False, "smoke_test": False, "import_path": None, "help": False}
    for arg in argv[1:]:
        if arg in ("--version", "-V"):
            opts["version"] = True
        elif arg in ("--help", "-h"):
            opts["help"] = True
        elif arg == "--smoke-test":
            opts["smoke_test"] = True
        elif not arg.startswith("-") and arg.lower().endswith(".zip") and opts["import_path"] is None:
            opts["import_path"] = arg
    return opts


def _print(text: str) -> None:
    if sys.stdout is not None:  # a windowed Windows build has no console
        print(text)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    opts = parse_args(argv)
    if opts["help"]:
        _print(__doc__.strip())
        return 0
    if opts["version"]:
        from firefox_theme_installer import __version__

        _print(f"Firefox Theme Installer {__version__}")
        return 0
    from firefox_theme_installer.ui.app import run

    return run(argv, import_path=opts["import_path"], smoke_test=opts["smoke_test"])


if __name__ == "__main__":
    sys.exit(main())
