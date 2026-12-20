"""Small helpers shared by the tests."""
import json
import time

from firefox_theme_installer.core.installer import BLOCK_END, BLOCK_START


def wait(qapp, cond, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def installed_profile(tmp_path):
    profile = tmp_path / "profile"
    chrome = profile / "chrome"
    (chrome / "icons").mkdir(parents=True)
    (chrome / "userChrome.css").write_text("/* mine */")
    (chrome / "icons" / "a.svg").write_text("<svg/>")
    (chrome / ".DS_Store").write_text("junk")
    (chrome / "selected_theme_data.json").write_text(json.dumps(
        {"title": "RealFire", "link": "https://github.com/a/RealFire", "description": "red", "tags": ["dark"]}))
    (profile / "user.js").write_text(
        'user_pref("mine", 1);\n' + BLOCK_START + '\nuser_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);\n'
        + BLOCK_END + "\n")
    return profile
