"""Translations: loading the language files and picking the system language."""

from __future__ import annotations

import json
import locale
import os
from pathlib import Path

from .. import I18N_DIR

LANGUAGES = {"en": "English", "tr": "Türkçe", "zh_CN": "简体中文"}
FALLBACK = "en"


def _flatten(data: dict, prefix: str = "") -> dict[str, str]:
    out = {}
    for key, value in data.items():
        full = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(_flatten(value, full + "."))
        else:
            out[full] = str(value)
    return out


def load_strings(lang: str, i18n_dir: Path = I18N_DIR) -> dict[str, str]:
    path = Path(i18n_dir) / f"{lang}.json"
    return _flatten(json.loads(path.read_text(encoding="utf-8")))


class Translator:
    def __init__(self, lang: str, i18n_dir: Path = I18N_DIR):
        self.lang = lang if lang in LANGUAGES else FALLBACK
        self._fallback = load_strings(FALLBACK, i18n_dir)
        self._strings = self._fallback if self.lang == FALLBACK else load_strings(self.lang, i18n_dir)

    def __call__(self, key: str, **kwargs) -> str:
        text = self._strings.get(key) or self._fallback.get(key) or key
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, IndexError, ValueError):
                return text
        return text


    def caps(self, key: str, **kwargs) -> str:
        """Upper-case text for small captions, with Turkish dotted/dotless i."""
        text = self(key, **kwargs)
        if self.lang == "tr":
            text = text.replace("i", "İ").replace("ı", "I")
        return text.upper()


def system_language(env=None) -> str | None:
    """'tr' for tr_TR.UTF-8, 'zh_CN' for zh_CN, None if unknown.
    (locale.getdefaultlocale is deprecated; read the env first.)"""
    env = os.environ if env is None else env
    raw = None
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        if env.get(var):
            raw = env[var].split(":")[0]
            break
    if raw is None:
        try:
            raw = locale.getlocale()[0]
        except ValueError:
            raw = None
    if not raw or raw in ("C", "POSIX"):
        return None
    code = raw.split(".")[0].replace("-", "_")
    if code in LANGUAGES:
        return code
    base = code.split("_")[0]
    if base in LANGUAGES:
        return base
    if base == "zh":
        return "zh_CN"
    # Windows names like "Turkish_Turkey"
    names = {"turkish": "tr", "english": "en", "chinese": "zh_CN"}
    return names.get(base.lower())
