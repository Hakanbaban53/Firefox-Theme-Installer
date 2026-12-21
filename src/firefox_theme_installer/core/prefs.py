"""user.js prefs: the block this app adds and the prefs a theme needs."""

from __future__ import annotations

import re

BLOCK_START = "// >>> Firefox Theme Installer >>>"
BLOCK_END = "// <<< Firefox Theme Installer <<<"

# Without this pref Firefox ignores userChrome.css entirely.
ESSENTIAL_PREFS = [
    'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);',
    'user_pref("svg.context-properties.content.enabled", true);',
]

_PREF_RE = re.compile(r'^\s*user_pref\(\s*"([^"]+)"\s*,\s*(.+?)\s*\)\s*;', re.M)


def parse_prefs(text: str) -> dict[str, str]:
    """{pref name: raw value} for every user_pref line; last one wins."""
    return {m.group(1): m.group(2) for m in _PREF_RE.finditer(text or "")}


def pref_lines(text: str) -> list[str]:
    return [f'user_pref("{k}", {v});' for k, v in parse_prefs(text).items()]


def strip_block(text: str) -> str:
    """Remove the block this app added to user.js earlier."""
    pattern = re.compile(re.escape(BLOCK_START) + r".*?" + re.escape(BLOCK_END) + r"\n?", re.S)
    return pattern.sub("", text or "")


def merge_user_js(existing: str, prefs: list[str]) -> str:
    """Keep the user's own user.js and append (or refresh) our block with the
    prefs the theme needs. The old app overwrote user.js instead."""
    base = strip_block(existing or "")
    current = parse_prefs(base)
    wanted = {}
    for line in prefs:
        for name, value in parse_prefs(line).items():
            if current.get(name) != value:
                wanted[name] = value
    if not wanted:
        return base
    block = [BLOCK_START] + [f'user_pref("{k}", {v});' for k, v in wanted.items()] + [BLOCK_END]
    if base and not base.endswith("\n"):
        base += "\n"
    return base + "\n".join(block) + "\n"
