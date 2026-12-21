import json
import sys
from datetime import datetime

import pytest

from firefox_theme_installer.core.backups import backup_folders as list_backups
from firefox_theme_installer.core.catalog import Theme
from firefox_theme_installer.core.fileops import Executor, Plan, posix_script, windows_script
from firefox_theme_installer.core.installer import (
    InstallOptions,
    build_install_plan,
    build_remove_plan,
    detect_installed_theme,
)
from firefox_theme_installer.core.prefs import BLOCK_START, merge_user_js, parse_prefs, strip_block

STYLES = 'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);'


def local_executor():
    # Everything under tmp_path is writable, so nothing is elevated.
    return Executor("linux", elevate=lambda s, k: (_ for _ in ()).throw(AssertionError("elevated")))


def make_theme(tmp_path):
    theme = tmp_path / "theme" / "chrome"
    (theme / "icons").mkdir(parents=True)
    (theme / "userChrome.css").write_text("/* theme */")
    (theme / "icons" / "a.svg").write_text("<svg/>")
    (theme / "user.js").write_text("ignored")
    (tmp_path / "theme" / "user.js").write_text('user_pref("browser.compactmode.show", true);\n')
    return theme


def test_merge_user_js_keeps_user_lines():
    existing = 'user_pref("my.pref", 1);\n'
    merged = merge_user_js(existing, [STYLES])
    assert merged.startswith(existing)
    assert BLOCK_START in merged and STYLES in merged
    # merging again doesn't duplicate
    again = merge_user_js(merged, [STYLES])
    assert again.count(BLOCK_START) == 1
    assert strip_block(again) == existing


def test_merge_user_js_skips_prefs_already_set():
    existing = STYLES + "\n"
    assert merge_user_js(existing, [STYLES]) == existing


def test_parse_prefs_last_wins():
    assert parse_prefs('user_pref("a", 1);\nuser_pref("a", 2);') == {"a": "2"}


def test_install_into_fresh_profile(tmp_path):
    theme_dir = make_theme(tmp_path)
    profile = tmp_path / "profile"
    profile.mkdir()
    meta = Theme("RealFire", "https://github.com/a/RealFire", tags=["dark"])
    plan = build_install_plan(InstallOptions(
        theme_dir=theme_dir, profile_dir=profile, theme=meta,
        theme_user_js=tmp_path / "theme" / "user.js"))
    result = local_executor().run(plan)
    assert result.ok, result.errors
    chrome = profile / "chrome"
    assert (chrome / "userChrome.css").read_text() == "/* theme */"
    assert (chrome / "icons" / "a.svg").is_file()
    assert not (chrome / "user.js").exists()
    prefs = parse_prefs((profile / "user.js").read_text())
    assert prefs["toolkit.legacyUserProfileCustomizations.stylesheets"] == "true"
    assert prefs["browser.compactmode.show"] == "true"
    assert json.loads((chrome / "selected_theme_data.json").read_text())["title"] == "RealFire"
    state = detect_installed_theme(profile)
    assert state.state == "known" and state.theme.title == "RealFire"


def test_install_backs_up_old_chrome_and_user_js(tmp_path):
    theme_dir = make_theme(tmp_path)
    profile = tmp_path / "profile"
    (profile / "chrome" / "old").mkdir(parents=True)
    (profile / "chrome" / "userChrome.css").write_text("/* old */")
    (profile / "user.js").write_text('user_pref("mine", 5);\n')
    plan = build_install_plan(InstallOptions(theme_dir, profile), now=datetime(2026, 12, 20, 15, 0, 0))
    assert local_executor().run(plan).ok
    backup = profile / "chrome.backup-20261220-150000"
    assert (backup / "userChrome.css").read_text() == "/* old */"
    assert not (profile / "chrome" / "old").exists()  # themes are not mixed
    assert (profile / "user.js.fti-backup").read_text() == 'user_pref("mine", 5);\n'
    assert 'user_pref("mine", 5);' in (profile / "user.js").read_text()


def test_reinstall_into_existing_chrome_does_not_nest(tmp_path):
    theme_dir = make_theme(tmp_path)
    profile = tmp_path / "profile"
    profile.mkdir()
    opts = InstallOptions(theme_dir, profile, backup_existing=False)
    assert local_executor().run(build_install_plan(opts)).ok
    assert local_executor().run(build_install_plan(opts)).ok
    # old `cp -r src dst` made chrome/icons/icons on the second run
    assert not (profile / "chrome" / "icons" / "icons").exists()


def test_script_loader_files_go_to_app_dir(tmp_path):
    theme_dir = make_theme(tmp_path)
    profile = tmp_path / "profile"
    profile.mkdir()
    app = tmp_path / "app"
    app.mkdir()
    ac = tmp_path / "fx-autoconfig"
    ac.mkdir()
    for name in ("config.js", "mozilla.cfg", "config-prefs.js", "local-settings.js"):
        (ac / name).write_text(name)
    (ac / "user.js").write_text('user_pref("userChromeJS.enabled", true);\n')
    plan = build_install_plan(InstallOptions(theme_dir, profile, app, ac, use_script_loader=True))
    assert local_executor().run(plan).ok
    assert (app / "config.js").read_text() == "config.js"
    assert (app / "defaults" / "pref" / "config-prefs.js").is_file()
    assert "userChromeJS.enabled" in (profile / "user.js").read_text()

    remove = build_remove_plan(profile, app)
    assert local_executor().run(remove).ok
    assert not (app / "config.js").exists()
    assert not (app / "defaults" / "pref" / "local-settings.js").exists()


def test_remove_keeps_users_own_user_js(tmp_path):
    theme_dir = make_theme(tmp_path)
    profile = tmp_path / "profile"
    profile.mkdir()
    (profile / "user.js").write_text('user_pref("mine", 5);\n')
    assert local_executor().run(build_install_plan(InstallOptions(theme_dir, profile))).ok
    assert local_executor().run(build_remove_plan(profile)).ok
    assert not (profile / "chrome").exists()
    assert (profile / "user.js").read_text() == 'user_pref("mine", 5);\n'
    assert not (profile / "user.js.fti-backup").exists()
    assert detect_installed_theme(profile).state == "none"


def test_remove_deletes_user_js_that_was_only_ours(tmp_path):
    theme_dir = make_theme(tmp_path)
    profile = tmp_path / "profile"
    profile.mkdir()
    assert local_executor().run(build_install_plan(InstallOptions(theme_dir, profile))).ok
    assert local_executor().run(build_remove_plan(profile)).ok
    assert not (profile / "user.js").exists()


def test_unknown_theme_detected(tmp_path):
    (tmp_path / "chrome").mkdir()
    (tmp_path / "chrome" / "userChrome.css").write_text("")
    assert detect_installed_theme(tmp_path).state == "unknown"
    assert detect_installed_theme(None).state == "none"


def test_elevated_steps_run_as_one_script(tmp_path):
    seen = []
    def elevate(script, os_key):
        seen.append(script)
        return 0, ""
    ex = Executor("linux", elevate=elevate, elevation_check=lambda op: "app" in str(op.dst))
    plan = Plan()
    plan.copy_file(tmp_path / "a", tmp_path / "app" / "a")
    plan.copy_file(tmp_path / "b", tmp_path / "app" / "b")
    (tmp_path / "a").write_text("a")
    (tmp_path / "b").write_text("b")
    plan.write_text(tmp_path / "local.txt", "hi")
    result = ex.run(plan)
    assert result.ok and len(seen) == 1
    assert (tmp_path / "local.txt").read_text() == "hi"


def test_cancelled_elevation_stops_before_profile_changes(tmp_path):
    ex = Executor("linux", elevate=lambda s, k: (126, "Request dismissed"),
                  elevation_check=lambda op: "app" in str(op.dst))
    plan = Plan()
    plan.copy_file(tmp_path / "a", tmp_path / "app" / "a")
    plan.write_text(tmp_path / "profile.txt", "x")
    result = ex.run(plan)
    assert not result.ok and result.errors
    assert not (tmp_path / "profile.txt").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="the POSIX script is never generated on Windows")
def test_scripts_quote_paths(tmp_path):
    plan = Plan()
    plan.copy_file("/tmp/a b/c'd", "/usr/lib/fire fox/x")
    plan.copy_tree("/tmp/src", "/usr/lib/firefox/dst")
    plan.remove("/usr/lib/firefox/config.js")
    sh = posix_script(plan.ops)
    assert "'/tmp/a b/c'\"'\"'d'" in sh
    assert "cp -R /tmp/src/. /usr/lib/firefox/dst/" in sh
    cmd = windows_script(plan.ops)
    assert 'copy /Y "' in cmd and "\r\n" in cmd


def test_windows_script_escapes_percent():
    plan = Plan()
    plan.remove(r"C:\Program Files\100%\x")
    assert "100%%" in windows_script(plan.ops)


@pytest.mark.skipif(sys.platform == "win32", reason="chmod can't make a folder read-only on Windows")
def test_needs_elevation_probes_real_write(tmp_path):
    from firefox_theme_installer.core.fileops import needs_elevation
    assert not needs_elevation(tmp_path / "new" / "deeper" / "file.txt")
    ro = tmp_path / "ro"
    ro.mkdir()
    ro.chmod(0o500)
    try:
        import os
        if os.geteuid() != 0:  # root can write anywhere
            assert needs_elevation(ro / "x")
    finally:
        ro.chmod(0o700)


def test_windows_preview_waits_for_browser(tmp_path):
    from firefox_theme_installer.core.preview import PreviewSession
    s = PreviewSession(tmp_path / "p", tmp_path, "C:/ff/firefox.exe", "windows")
    assert s.command()[-1] == "-wait-for-browser"


def make_simple_theme(tmp_path):
    theme = tmp_path / "theme"
    theme.mkdir()
    (theme / "userChrome.css").write_text("new")
    return theme


def test_install_skips_repository_junk(tmp_path):
    theme = tmp_path / "repo"
    (theme / ".github" / "workflows").mkdir(parents=True)
    (theme / ".git").mkdir()
    (theme / "userChrome.css").write_text("x")
    (theme / ".DS_Store").write_text("x")
    profile = tmp_path / "profile"
    profile.mkdir()
    assert Executor("linux").run(build_install_plan(InstallOptions(theme, profile))).ok
    chrome = profile / "chrome"
    assert (chrome / "userChrome.css").is_file()
    assert not (chrome / ".github").exists() and not (chrome / ".git").exists()
    assert not (chrome / ".DS_Store").exists()


def test_backup_off_replaces_old_chrome(tmp_path):
    theme = make_simple_theme(tmp_path)
    profile = tmp_path / "p"
    (profile / "chrome" / "old").mkdir(parents=True)
    plan = build_install_plan(InstallOptions(theme, profile, backup_existing=False))
    assert Executor("linux").run(plan).ok
    assert not (profile / "chrome" / "old").exists() and not list_backups(profile)


def test_keep_only_recent_backups(tmp_path):
    theme = make_simple_theme(tmp_path)
    profile = tmp_path / "p"
    for stamp in ("20260101-000000", "20260201-000000", "20260301-000000"):
        (profile / f"chrome.backup-{stamp}").mkdir(parents=True)
    (profile / "chrome").mkdir()
    plan = build_install_plan(InstallOptions(theme, profile, keep_backups=2), now=datetime(2026, 12, 20))
    assert Executor("linux").run(plan).ok
    assert [p.name for p in list_backups(profile)] == ["chrome.backup-20260301-000000", "chrome.backup-20261220-000000"]
