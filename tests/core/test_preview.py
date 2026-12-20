"""Preview profile."""

from firefox_theme_installer.core.fileops import Executor
from firefox_theme_installer.core.preview import PreviewSession


class FakeProc:
    def __init__(self, cmd):
        self.cmd = cmd
    def wait(self):
        return 0


def test_preview_uses_plain_folder_and_cleans_up(tmp_path):
    theme = tmp_path / "theme"
    (theme / "img").mkdir(parents=True)
    (theme / "userChrome.css").write_text("x")
    preview = tmp_path / "preview"
    seen = {}

    def popen(cmd):
        seen["cmd"] = cmd
        # while Firefox "runs", the temp profile is ready
        seen["css"] = (preview / "chrome" / "userChrome.css").is_file()
        seen["userjs"] = (preview / "user.js").read_text()
        return FakeProc(cmd)

    s = PreviewSession(preview, theme, "/usr/bin/firefox", "linux", popen=popen)
    assert s.run() == 0
    assert seen["cmd"][:3] == ["/usr/bin/firefox", "-no-remote", "-new-instance"]
    assert "-CreateProfile" not in seen["cmd"]
    assert seen["css"] and "legacyUserProfileCustomizations" in seen["userjs"]
    assert not preview.exists()


def test_preview_never_removes_existing_loader_files(tmp_path):
    theme = tmp_path / "theme"
    theme.mkdir()
    (theme / "userChrome.css").write_text("x")
    app = tmp_path / "app"
    app.mkdir()
    (app / "config.js").write_text("users own")
    ac = tmp_path / "ac"
    ac.mkdir()
    for n in ("config.js", "mozilla.cfg"):
        (ac / n).write_text("ours")
    s = PreviewSession(tmp_path / "p", theme, "ff", "linux", app_dir=app, autoconfig_dir=ac,
                       use_script_loader=True, executor=Executor("linux"),
                       popen=lambda cmd: FakeProc(cmd))
    s.run()
    assert (app / "config.js").read_text() == "users own"
    assert not (app / "mozilla.cfg").exists()


def test_only_processes_on_the_preview_profile_match(tmp_path):
    from firefox_theme_installer.core.preview import preview_pids

    preview = tmp_path / "firefox_theme_preview"
    processes = [
        (101, f"/usr/lib/firefox/firefox -no-remote -new-instance -profile {preview}"),
        (102, "/usr/lib/firefox/firefox"),  # the user's own Firefox
        (103, "/usr/lib/firefox/firefox -P work"),  # another profile of theirs
        (104, f"/usr/lib/firefox/firefox -profile {preview}2"),  # a different folder
        (105, f"vim {preview}/user.js"),  # not Firefox
        (106, f'"C:\\Program Files\\Mozilla Firefox\\firefox.exe" -profile "{preview}" -wait-for-browser'),
    ]
    assert preview_pids(preview, processes) == [101, 106]


def test_new_preview_closes_the_old_one_first(tmp_path):
    theme = tmp_path / "theme"
    theme.mkdir()
    (theme / "userChrome.css").write_text("x")
    preview = tmp_path / "preview"
    events = []
    running = [[(500, f"firefox -profile {preview}"), (600, "firefox")]]  # an old preview + the user's

    s = PreviewSession(preview, theme, "firefox", "linux", popen=lambda cmd: (events.append("start"), FakeProc(cmd))[1])
    s._list = lambda: running[0]

    def stop(pids, os_key):
        events.append(("stop", pids))
        running[0] = [p for p in running[0] if p[0] not in pids]

    s._stop = stop
    s.run(poll=0)
    assert events[0] == ("stop", [500]) and events[1] == "start"  # the user's Firefox (600) is left alone


def test_profile_is_kept_until_handed_off_firefox_closes(tmp_path):
    """A launcher that returns at once must not take the profile away."""
    theme = tmp_path / "theme"
    theme.mkdir()
    (theme / "userChrome.css").write_text("x")
    preview = tmp_path / "preview"
    checks = []
    s = PreviewSession(preview, theme, "firefox", "linux", popen=lambda cmd: FakeProc(cmd))
    state = {"open": 3}

    def listing():
        checks.append(preview.exists())
        state["open"] -= 1
        return [(700, f"firefox -profile {preview}")] if state["open"] > 0 else []

    s._list = listing
    s._stop = lambda pids, os_key: None
    s.run(poll=0)
    assert checks == [False, True, True]  # before start, then still there while Firefox ran
    assert not preview.exists()


def test_stop_ends_a_real_process(tmp_path):
    import subprocess
    import sys

    from firefox_theme_installer.core.preview import _alive, stop_processes

    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        stop_processes([proc.pid], "windows" if sys.platform == "win32" else "linux", wait=5)
        proc.wait(timeout=10)
        assert not _alive(proc.pid)
    finally:
        if proc.poll() is None:
            proc.kill()
