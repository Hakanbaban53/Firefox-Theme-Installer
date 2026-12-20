# Adding a new language

All strings for one language live in a single file:
`src/firefox_theme_installer/i18n/<code>.json` (the tkinter version had one
file per page, 14 per language).

1. Copy `en.json` to `<code>.json` (for example `fr.json`).
2. Translate the values. Keep the keys and keep placeholders such as
   `{version}`, `{title}`, `{count}`, `{page}` and `{pages}` as they are.
3. Add the language to `LANGUAGES` in `src/firefox_theme_installer/core/i18n.py`,
   for example `"fr": "Français"`.
4. Run `pytest`. `test_every_language_has_every_key` and
   `test_placeholders_match` fail if a key or placeholder is missing.
5. Start the app and pick the language in Settings. It
   switches right away and is remembered in `settings.json` in the cache folder.

A missing key falls back to English instead of crashing.
