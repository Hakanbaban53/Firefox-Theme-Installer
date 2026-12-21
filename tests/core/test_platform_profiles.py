import os
from pathlib import Path

import pytest

from firefox_theme_installer.core.platform import detect_os, find_firefox_executable, get_platform
from firefox_theme_installer.core.profiles import all_profiles, default_profile, find_default_profile, read_profiles


def test_detect_os():
    assert detect_os("Windows") == "windows"
    assert detect_os("Darwin") == "macos"
    assert detect_os("Linux") == "linux"
    assert detect_os("FreeBSD") == "linux"


def test_linux_paths_follow_xdg(tmp_path):
    info = get_platform("linux", env={"XDG_CACHE_HOME": str(tmp_path / "c")}, home=tmp_path)
    assert info.cache_dir == tmp_path / "c" / "Firefox Theme Installer"
    assert info.themes_dir == info.cache_dir / "themes"
    assert tmp_path / ".mozilla" / "firefox" in info.firefox_data_dirs
    assert tmp_path / ".config" / "mozilla" / "firefox" in info.firefox_data_dirs


def test_macos_paths_are_in_home(tmp_path):
    info = get_platform("macos", env={}, home=tmp_path)
    # The old code used /Library/... (system-wide) instead of ~/Library/...
    assert info.firefox_data_dirs == [tmp_path / "Library" / "Application Support" / "Firefox"]
    assert info.app_dir_candidates[0] == Path("/Applications/Firefox.app/Contents/Resources")


def test_windows_paths_use_env(tmp_path):
    env = {"APPDATA": str(tmp_path / "Roaming"), "LOCALAPPDATA": str(tmp_path / "Local"),
           "ProgramFiles": str(tmp_path / "PF")}
    info = get_platform("windows", env=env, home=tmp_path)
    assert info.firefox_data_dirs == [tmp_path / "Roaming" / "Mozilla" / "Firefox"]
    assert info.cache_dir == tmp_path / "Local" / "Firefox Theme Installer"
    assert info.app_dir_candidates[0] == tmp_path / "PF" / "Mozilla Firefox"


def test_find_executable(tmp_path):
    info = get_platform("linux", env={}, home=tmp_path)
    (tmp_path / "firefox").write_text("")
    assert find_firefox_executable(info, tmp_path) == str(tmp_path / "firefox")


INI_MODERN = """[Install4F96D1932A9F858E]
Default=Profiles/abcd.default-release
Locked=1

[Profile1]
Name=default
IsRelative=1
Path=Profiles/xyz.default
Default=1

[Profile0]
Name=default-release
IsRelative=1
Path=Profiles/abcd.default-release

[General]
StartWithLastProfile=1
Version=2
"""


def write_ini(folder: Path, text: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "profiles.ini").write_text(text)
    return folder


def test_install_section_wins(tmp_path):
    ff = write_ini(tmp_path / "ff", INI_MODERN)
    assert default_profile(ff) == ff / "Profiles/abcd.default-release"


def test_install_section_not_first_line(tmp_path):
    # The old regex needed Default= to be the first line of the section.
    text = "[InstallABC]\nLocked=1\nDefault=Profiles/p1\n\n[Profile0]\nPath=Profiles/p0\nIsRelative=1\n"
    ff = write_ini(tmp_path / "ff", text)
    assert default_profile(ff) == ff / "Profiles/p1"


def test_profile_default_flag_without_install_section(tmp_path):
    text = ("[Profile0]\nName=a\nIsRelative=1\nPath=Profiles/a\n\n"
            "[Profile1]\nName=b\nIsRelative=1\nPath=Profiles/b\nDefault=1\n")
    ff = write_ini(tmp_path / "ff", text)
    assert default_profile(ff) == ff / "Profiles/b"


def test_absolute_profile_path(tmp_path):
    abs_profile = tmp_path / "elsewhere" / "p"
    text = f"[Profile0]\nName=a\nIsRelative=0\nPath={abs_profile}\n"
    ff = write_ini(tmp_path / "ff", text)
    assert default_profile(ff) == abs_profile


def test_read_profiles_marks_default(tmp_path):
    ff = write_ini(tmp_path / "ff", INI_MODERN)
    profiles = read_profiles(ff)
    assert {p.name for p in profiles} == {"default", "default-release"}
    assert [p.name for p in profiles if p.is_default] == ["default-release"]


def test_missing_ini(tmp_path):
    assert default_profile(tmp_path) is None
    assert read_profiles(tmp_path) == []


def test_find_default_profile_checks_each_dir(tmp_path):
    info = get_platform("linux", env={}, home=tmp_path)
    # only the XDG location has a profiles.ini
    xdg = write_ini(tmp_path / ".config" / "mozilla" / "firefox", INI_MODERN)
    assert find_default_profile(info) == xdg / "Profiles/abcd.default-release"


def test_all_profiles_lists_every_data_dir(tmp_path):
    info = get_platform("linux", env={}, home=tmp_path)
    a = tmp_path / ".mozilla" / "firefox"
    b = tmp_path / ".config" / "mozilla" / "firefox"
    for d, name in ((a, "one"), (b, "two")):
        d.mkdir(parents=True)
        (d / "profiles.ini").write_text(f"[Profile0]\nName={name}\nIsRelative=1\nPath={name}\nDefault=1\n")
    assert [p.name for p in all_profiles(info)] == ["one", "two"]


def test_portable_folder_next_to_the_app(tmp_path):
    from firefox_theme_installer.core.platform import PORTABLE_DIR_NAME, portable_dir

    assert portable_dir({}, tmp_path) is None  # no folder: normal install
    (tmp_path / PORTABLE_DIR_NAME).mkdir()
    assert portable_dir({}, tmp_path) == tmp_path / PORTABLE_DIR_NAME
    assert portable_dir({}, None) is None  # a source checkout never is
    assert portable_dir({"FTI_DATA_DIR": str(tmp_path / "x")}, None) == tmp_path / "x"


def test_built_app_folder_is_where_the_program_sits(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from types import SimpleNamespace

    from firefox_theme_installer.ui import app

    assert app.built_app_folder() is None  # from source
    monkeypatch.setitem(vars(app), "__compiled__", SimpleNamespace(standalone=True, containing_dir=str(tmp_path)))
    assert app.built_app_folder() == tmp_path
    monkeypatch.setitem(vars(app), "__compiled__", SimpleNamespace(standalone=False, containing_dir=str(tmp_path)))
    assert app.built_app_folder() is None  # pip install compiled in place: not a bundle


def test_data_dir_moves_every_app_folder(tmp_path):
    info = get_platform("windows", env={}, home=tmp_path, data_dir=tmp_path / "data")
    assert info.portable and info.cache_dir == tmp_path / "data"
    assert info.settings_file == tmp_path / "data" / "settings.json"
    assert info.themes_dir == tmp_path / "data" / "themes"
    assert not get_platform("windows", env={}, home=tmp_path).portable


@pytest.mark.skipif(os.name == "nt", reason="the lock link and .parentlock are Linux and macOS")
def test_profile_in_use(tmp_path):
    import subprocess
    import sys

    from firefox_theme_installer.core.profiles import profile_in_use

    assert not profile_in_use(tmp_path) and not profile_in_use(None)
    (tmp_path / "lock").symlink_to("127.0.1.1:+999999999")  # left by a crash: no such process
    assert not profile_in_use(tmp_path)
    (tmp_path / "lock").unlink()
    (tmp_path / "lock").symlink_to(f"127.0.1.1:+{os.getpid()}")
    assert profile_in_use(tmp_path)
    (tmp_path / "lock").unlink()
    # another process holding the lock on .parentlock, as Firefox does
    lock = tmp_path / ".parentlock"
    lock.write_text("")
    holder = subprocess.Popen(
        [sys.executable, "-c", "import fcntl,sys,time; f=open(sys.argv[1],'r+'); fcntl.lockf(f, fcntl.LOCK_EX); "
         "print('ok', flush=True); time.sleep(30)", str(lock)], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "ok"
        assert profile_in_use(tmp_path)
    finally:
        holder.kill()
        holder.wait()
    assert not profile_in_use(tmp_path)
