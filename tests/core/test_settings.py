"""settings.json values and saving."""

import json

from firefox_theme_installer.core.settings import Settings


def test_settings_defaults_and_types(tmp_path):
    s = Settings(tmp_path / "s.json")
    assert s.get("theme_mode") == "system" and s.get("backup_chrome") is True
    s.set("keep_backups", 3)
    s.data["backup_chrome"] = "yes"  # hand-edited nonsense falls back
    assert Settings(tmp_path / "s.json").get("keep_backups") == 3
    assert s.get("backup_chrome") is True


def test_settings_reject_bool_for_number_and_save_atomically(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"keep_backups": True, "backup_chrome": 1}))
    s = Settings(path)
    assert s.get("keep_backups") == 0 and s.get("backup_chrome") is True  # wrong types fall back
    s.set("keep_backups", 3)
    assert json.loads(path.read_text())["keep_backups"] == 3
    assert not path.with_name("settings.json.tmp").exists()


def test_settings_roundtrip(tmp_path):
    s = Settings(tmp_path / "settings.json")
    assert s.language({"LANG": "tr_TR.UTF-8"}) == "tr"
    s.set_language("zh_CN")
    assert Settings(tmp_path / "settings.json").language({"LANG": "tr_TR"}) == "zh_CN"
    (tmp_path / "bad.json").write_text("{oops")
    assert Settings(tmp_path / "bad.json").language({}) == "en"
