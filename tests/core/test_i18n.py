"""Translation files and the translator."""

from pathlib import Path

from firefox_theme_installer.core.i18n import LANGUAGES, Translator, load_strings, system_language


def test_every_language_has_every_key():
    en = set(load_strings("en"))
    for code in LANGUAGES:
        assert set(load_strings(code)) == en, code


def test_placeholders_match():
    import re
    en = load_strings("en")
    for code in LANGUAGES:
        for key, text in load_strings(code).items():
            assert set(re.findall(r"{(\w+)}", text)) == set(re.findall(r"{(\w+)}", en[key])), (code, key)


def test_translator_formats_and_falls_back():
    t = Translator("tr")
    assert t("nav.install") == "Kur"
    assert t("picker.page", page=2, pages=5) == "Sayfa 2 / 5"
    assert t("no.such.key") == "no.such.key"
    assert Translator("xx").lang == "en"


def test_system_language():
    assert system_language({"LANG": "tr_TR.UTF-8"}) == "tr"
    assert system_language({"LANG": "zh_CN.UTF-8"}) == "zh_CN"
    assert system_language({"LANG": "zh_TW.UTF-8"}) == "zh_CN"
    assert system_language({"LANG": "de_DE.UTF-8"}) is None
    assert system_language({"LANG": "C"}) is None
    assert system_language({"LC_ALL": "Turkish_Turkey.1254"}) == "tr"


def test_caps_handles_turkish_i():
    assert Translator("tr").caps("inputs.csl_name") == "ÖZEL KOMUT YÜKLEYİCİ"
    assert Translator("en").caps("inputs.csl_name") == "CUSTOM SCRIPT LOADER"


def test_every_key_used_in_code_exists():
    import re
    src_dir = Path(__file__).resolve().parents[2] / "src"
    code = "\n".join(p.read_text(encoding="utf-8") for p in src_dir.rglob("*.py"))
    used = set(re.findall(r"""(?<![\w])tr(?:\.caps)?\(\s*["']([a-z_]+\.[a-zA-Z_]+)["']""", code))
    assert used, "no keys found; the pattern is wrong"
    missing = used - set(load_strings("en"))
    assert not missing, missing
