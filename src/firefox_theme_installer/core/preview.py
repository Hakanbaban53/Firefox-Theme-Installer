"""Try a theme in a throwaway Firefox profile without touching the real one."""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

from .autoconfig import APP_TARGETS
from .downloader import is_junk
from .fileops import Executor, LogCallback, Plan
from .installer import ESSENTIAL_PREFS, merge_user_js, pref_lines


class PreviewError(RuntimeError):
    pass


# Finding the preview's Firefox -------------------------------------------------
# A preview Firefox is recognized only by its command line holding our own
# preview profile folder ("-profile <preview_dir>"). The user's normal Firefox
# windows never have that folder on their command line, so they are never
# touched, whatever else is running.

def list_processes(os_key: str) -> list[tuple[int, str]]:
    """(pid, command line) of running processes, best effort."""
    out: list[tuple[int, str]] = []
    try:
        if os_key == "linux" and Path("/proc").is_dir():
            for entry in Path("/proc").iterdir():
                if entry.name.isdigit():
                    try:
                        raw = (entry / "cmdline").read_bytes()
                    except OSError:
                        continue
                    if raw:
                        out.append((int(entry.name), raw.replace(b"\0", b" ").decode(errors="replace")))
        elif os_key == "windows":
            ps = ("Get-CimInstance Win32_Process -Filter \"Name='firefox.exe'\" | "
                  "ForEach-Object { \"$($_.ProcessId)`t$($_.CommandLine)\" }")
            proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                                  capture_output=True, text=True, timeout=20, check=False,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for line in proc.stdout.splitlines():
                pid, _, cmd = line.partition("\t")
                if pid.strip().isdigit():
                    out.append((int(pid), cmd))
        else:
            proc = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True,
                                  timeout=20, check=False)
            for line in proc.stdout.splitlines():
                pid, _, cmd = line.strip().partition(" ")
                if pid.isdigit():
                    out.append((int(pid), cmd))
    except (OSError, subprocess.SubprocessError):
        pass
    return out


def preview_pids(preview_dir: Path, processes: list[tuple[int, str]]) -> list[int]:
    """Processes started with our preview profile (and not this app itself)."""
    # the folder must end there: /tmp/x_preview must not match /tmp/x_preview2
    folder = re.compile(re.escape(str(Path(preview_dir))) + r"""(?=$|[\s"'/\\])""")
    own = os.getpid()
    return [
        pid for pid, cmd in processes
        if pid != own and "-profile" in cmd and "firefox" in cmd.lower() and folder.search(cmd)
    ]


def stop_processes(pids: list[int], os_key: str, alive=None, wait: float = 5.0) -> None:
    """Ask the processes to close, then force them after `wait` seconds."""
    alive = alive or _alive
    if not pids:
        return
    if os_key == "windows":
        args = [x for pid in pids for x in ("/PID", str(pid))]
        _quiet_run(["taskkill", *args, "/T"])
    else:
        for pid in pids:
            _signal(pid, signal.SIGTERM)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline and any(alive(pid) for pid in pids):
        time.sleep(0.2)
    left = [pid for pid in pids if alive(pid)]
    if left:
        if os_key == "windows":
            _quiet_run(["taskkill", *[x for pid in left for x in ("/PID", str(pid))], "/T", "/F"])
        else:
            for pid in left:
                _signal(pid, getattr(signal, "SIGKILL", signal.SIGTERM))


def _quiet_run(cmd):
    try:
        subprocess.run(cmd, capture_output=True, timeout=20, check=False,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        pass


def _signal(pid: int, sig) -> None:
    try:
        os.kill(pid, sig)
    except OSError:
        pass


def _alive(pid: int) -> bool:
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                             check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    # a finished child that wasn't collected yet still answers kill(0)
    try:
        return Path(f"/proc/{pid}/status").read_text().find("State:\tZ") < 0
    except OSError:
        return True


class PreviewSession:
    """Copies the theme into a temporary profile folder and starts Firefox
    with `-profile <folder>`.

    The old code ran `firefox -CreateProfile`, which added a leftover
    "temp_theme_profile" entry to profiles.ini every time. Starting Firefox
    on a plain folder needs no registration.
    """

    def __init__(
        self,
        preview_dir: Path,
        theme_dir: Path,
        firefox: str | None,
        os_key: str,
        theme_user_js: Path | None = None,
        app_dir: Path | None = None,
        autoconfig_dir: Path | None = None,
        use_script_loader: bool = False,
        executor: Executor | None = None,
        popen=subprocess.Popen,
    ):
        self.preview_dir = Path(preview_dir)
        self.theme_dir = Path(theme_dir)
        self.firefox = firefox
        self.os_key = os_key
        self.theme_user_js = theme_user_js
        self.app_dir = Path(app_dir) if app_dir else None
        self.autoconfig_dir = Path(autoconfig_dir) if autoconfig_dir else None
        self.use_script_loader = use_script_loader
        self.executor = executor or Executor(os_key)
        self._popen = popen
        self._added_app_files: list[Path] = []
        self._list = lambda: list_processes(os_key)  # replaced in tests
        self._stop = stop_processes
        self._proc = None
        self.stopped = False

    def prepare(self, log: LogCallback | None = None) -> None:
        self.cleanup_profile()
        chrome = self.preview_dir / "chrome"
        chrome.mkdir(parents=True)
        for item in self.theme_dir.iterdir():
            if item.name == "user.js" or is_junk(item):
                continue
            if item.is_dir():
                shutil.copytree(item, chrome / item.name, symlinks=True)
            else:
                shutil.copy2(item, chrome / item.name)
        prefs = list(ESSENTIAL_PREFS)
        prefs += [
            'user_pref("browser.shell.checkDefaultBrowser", false);',
            'user_pref("browser.aboutwelcome.enabled", false);',
            'user_pref("datareporting.policy.dataSubmissionEnabled", false);',
        ]
        if self.theme_user_js and Path(self.theme_user_js).is_file():
            prefs += pref_lines(Path(self.theme_user_js).read_text(encoding="utf-8", errors="replace"))
        if self.use_script_loader and self.autoconfig_dir and (self.autoconfig_dir / "user.js").is_file():
            prefs += pref_lines((self.autoconfig_dir / "user.js").read_text(encoding="utf-8", errors="replace"))
        (self.preview_dir / "user.js").write_text(merge_user_js("", prefs), encoding="utf-8")

        # Script loader files only matter in the program folder. Add the ones
        # that are missing and remember them, so cleanup never deletes files
        # the user installed themselves (the old preview did).
        if self.use_script_loader and self.app_dir and self.autoconfig_dir:
            plan = Plan()
            for name, sub in APP_TARGETS.items():
                src = self.autoconfig_dir / name
                dst = self.app_dir / sub / name
                if src.is_file() and not dst.exists():
                    plan.copy_file(src, dst)
                    self._added_app_files.append(dst)
            if plan.ops:
                result = self.executor.run(plan, log=log)
                if not result.ok:
                    self._added_app_files.clear()

    def command(self) -> list[str]:
        if not self.firefox:
            raise PreviewError("Firefox executable not found.")
        cmd = [self.firefox, "-no-remote", "-new-instance", "-profile", str(self.preview_dir)]
        if self.os_key == "windows":
            # firefox.exe hands off to another process and exits; without this
            # we'd delete the preview profile while Firefox is still using it.
            cmd.append("-wait-for-browser")
        return cmd

    def running_pids(self) -> list[int]:
        return preview_pids(self.preview_dir, self._list())

    def close_running(self) -> None:
        """Close preview windows still open from an earlier preview (also one
        left over from an earlier run of the app). Nothing else is touched."""
        self._stop(self.running_pids(), self.os_key)

    def run(self, log: LogCallback | None = None, poll: float = 1.0) -> int:
        """Close an older preview, prepare, start Firefox, wait until every
        Firefox on the preview profile has closed, clean up."""
        cmd = self.command()  # fails early when Firefox isn't found
        self.close_running()
        self.prepare(log)
        try:
            self._proc = self._popen(cmd)
            code = self._proc.wait()
            # Some launchers (snap, flatpak, wrapper scripts) hand Firefox off
            # and return at once. Keep the profile until Firefox is really gone,
            # or the preview loses its theme while it's still open.
            while not self.stopped and self.running_pids():
                time.sleep(poll)
            return code
        except OSError as exc:
            raise PreviewError(str(exc)) from exc
        finally:
            self._proc = None
            self.cleanup(log)

    def stop(self) -> None:
        """Close this preview's Firefox (from the UI's Close Preview button,
        or when the app quits). run() then cleans up and returns."""
        self.stopped = True
        proc = self._proc
        pids = self.running_pids()
        if proc is not None and getattr(proc, "pid", None) and proc.pid not in pids:
            pids.append(proc.pid)
        self._stop(pids, self.os_key)

    def cleanup_profile(self) -> None:
        if self.preview_dir.is_dir():
            shutil.rmtree(self.preview_dir, ignore_errors=True)
        elif self.preview_dir.exists():
            self.preview_dir.unlink()

    def cleanup(self, log: LogCallback | None = None) -> None:
        self.cleanup_profile()
        if self._added_app_files:
            plan = Plan()
            for path in self._added_app_files:
                plan.remove(path)
            self.executor.run(plan, log=log)
            self._added_app_files.clear()
