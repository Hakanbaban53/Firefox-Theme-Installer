"""File operation plans.

Install and remove are built as a list of operations first, then run. Steps
the user can write to run directly with shutil; steps that need admin rights
(for example the Firefox program folder) are collected into one script that
runs once through pkexec (Linux), osascript (macOS) or UAC (Windows), so the
user is asked for a password once.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .logs import get_logger

_log = get_logger("fileops")
LogCallback = Callable[[str], None]
ProgressCallback = Callable[[int, int], None]


@dataclass(frozen=True)
class Op:
    kind: str  # mkdir | copy_file | copy_tree | remove | move | write_text
    dst: Path
    src: Path | None = None
    text: str | None = None

    def describe(self) -> str:
        if self.kind == "mkdir":
            return f"Create folder {self.dst}"
        if self.kind == "copy_file":
            return f"Copy {self.src} -> {self.dst}"
        if self.kind == "copy_tree":
            return f"Copy folder {self.src} -> {self.dst}"
        if self.kind == "remove":
            return f"Remove {self.dst}"
        if self.kind == "move":
            return f"Move {self.src} -> {self.dst}"
        if self.kind == "write_text":
            return f"Write {self.dst}"
        return f"{self.kind} {self.dst}"


@dataclass
class Plan:
    ops: list[Op] = field(default_factory=list)

    def mkdir(self, dst): self.ops.append(Op("mkdir", Path(dst)))
    def copy_file(self, src, dst): self.ops.append(Op("copy_file", Path(dst), Path(src)))
    def copy_tree(self, src, dst): self.ops.append(Op("copy_tree", Path(dst), Path(src)))
    def remove(self, dst): self.ops.append(Op("remove", Path(dst)))
    def move(self, src, dst): self.ops.append(Op("move", Path(dst), Path(src)))
    def write_text(self, dst, text): self.ops.append(Op("write_text", Path(dst), text=text))

    def __len__(self):
        return len(self.ops)


@dataclass
class Result:
    ok: bool = True
    done: int = 0
    errors: list[str] = field(default_factory=list)


def nearest_folder(path: Path) -> Path | None:
    """The closest folder of `path` that exists (the one a write lands in)."""
    p = Path(path)
    while not p.exists():
        if p.parent == p:
            return None
        p = p.parent
    return p if p.is_dir() else p.parent


def needs_elevation(path: Path) -> bool:
    """True if the nearest existing folder of `path` isn't writable by us."""
    target = nearest_folder(path)
    if target is None:
        return True
    if not os.access(target, os.W_OK):
        return True
    # On Windows os.access ignores folder permissions (Program Files looks
    # writable), so try writing for real.
    try:
        with tempfile.TemporaryFile(dir=target):
            pass
    except OSError:
        return True
    return False


def _op_paths(op: Op) -> list[Path]:
    if op.kind in ("remove", "move"):
        return [op.dst.parent] + ([op.src.parent] if op.src else [])
    return [op.dst]


def _op_needs_elevation(op: Op, cache: dict | None = None) -> bool:
    """Checks each folder once per run (the write test creates a temp file)."""
    cache = {} if cache is None else cache
    for p in _op_paths(op):
        key = nearest_folder(p)
        if key not in cache:
            cache[key] = needs_elevation(p)
        if cache[key]:
            return True
    return False


def run_local(op: Op) -> None:
    if op.kind == "mkdir":
        op.dst.mkdir(parents=True, exist_ok=True)
    elif op.kind == "copy_file":
        op.dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(op.src, op.dst)
    elif op.kind == "copy_tree":
        shutil.copytree(op.src, op.dst, dirs_exist_ok=True)
    elif op.kind == "remove":
        if op.dst.is_dir() and not op.dst.is_symlink():
            shutil.rmtree(op.dst)
        elif op.dst.exists() or op.dst.is_symlink():
            op.dst.unlink()
    elif op.kind == "move":
        op.dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(op.src), str(op.dst))
    elif op.kind == "write_text":
        op.dst.parent.mkdir(parents=True, exist_ok=True)
        op.dst.write_text(op.text or "", encoding="utf-8")
    else:
        raise ValueError(f"unknown operation {op.kind}")


# elevated scripts -------------------------------------------------------
def _stage_text(op: Op, staging: Path) -> Op:
    """Elevated write_text becomes a copy from a staged temp file."""
    staged = staging / f"staged-{abs(hash(str(op.dst)))}-{op.dst.name}"
    staged.write_text(op.text or "", encoding="utf-8")
    return Op("copy_file", op.dst, staged)


def posix_script(ops: list[Op]) -> str:
    q = shlex.quote
    lines = ["#!/bin/sh", "set -e"]
    for op in ops:
        d = q(str(op.dst))
        if op.kind == "mkdir":
            lines.append(f"mkdir -p {d}")
        elif op.kind == "copy_file":
            lines.append(f"mkdir -p {q(str(op.dst.parent))}")
            lines.append(f"cp -f {q(str(op.src))} {d}")
        elif op.kind == "copy_tree":
            # copy the folder's *contents* so an existing target isn't nested
            lines.append(f"mkdir -p {d}")
            lines.append(f"cp -R {q(str(op.src))}/. {d}/")
        elif op.kind == "remove":
            lines.append(f"rm -rf {d}")
        elif op.kind == "move":
            lines.append(f"mkdir -p {q(str(op.dst.parent))}")
            lines.append(f"mv -f {q(str(op.src))} {d}")
        else:
            raise ValueError(f"cannot script {op.kind}")
    return "\n".join(lines) + "\n"


def windows_script(ops: list[Op]) -> str:
    def q(p: Path) -> str:
        return '"' + str(p).replace("%", "%%") + '"'

    lines = ["@echo off", "setlocal"]
    for op in ops:
        if op.kind == "mkdir":
            lines.append(f"if not exist {q(op.dst)} mkdir {q(op.dst)}")
        elif op.kind == "copy_file":
            lines.append(f"if not exist {q(op.dst.parent)} mkdir {q(op.dst.parent)}")
            lines.append(f"copy /Y {q(op.src)} {q(op.dst)} >nul || exit /b 1")
        elif op.kind == "copy_tree":
            lines.append(f"xcopy /E /I /Y /Q {q(op.src)} {q(op.dst)} >nul || exit /b 1")
        elif op.kind == "remove":
            lines.append(f"rd /S /Q {q(op.dst)} 2>nul")
            lines.append(f"del /F /Q {q(op.dst)} 2>nul")
        elif op.kind == "move":
            lines.append(f"move /Y {q(op.src)} {q(op.dst)} >nul || exit /b 1")
        else:
            raise ValueError(f"cannot script {op.kind}")
    lines.append("exit /b 0")
    return "\r\n".join(lines) + "\r\n"


def run_elevated_script(script: str, os_key: str) -> tuple[int, str]:
    """Run a script with admin rights. Returns (exit code, output)."""
    suffix = ".cmd" if os_key == "windows" else ".sh"
    fd, path = tempfile.mkstemp(prefix="fti-", suffix=suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(script)
        if os_key == "windows":
            ps_path = path.replace("'", "''")  # PowerShell single-quote escape
            ps = (
                "$p = Start-Process -FilePath cmd.exe -ArgumentList '/c', "
                f"'\"{ps_path}\"' -Verb RunAs -Wait -PassThru -WindowStyle Hidden; exit $p.ExitCode"
            )
            cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps]
        elif os_key == "macos":
            as_path = path.replace("\\", "\\\\").replace('"', '\\"')  # AppleScript string escape
            apple = f'do shell script "/bin/sh " & quoted form of "{as_path}" with administrator privileges'
            cmd = ["osascript", "-e", apple]
        else:
            if not shutil.which("pkexec"):
                return 127, "pkexec was not found; cannot ask for admin rights."
            cmd = ["pkexec", "/bin/sh", path]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        except OSError as exc:  # powershell/osascript missing or not runnable
            return 127, f"Could not ask for admin rights: {exc}"
        return proc.returncode, (proc.stdout + proc.stderr).strip()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


class Executor:
    def __init__(self, os_key: str, elevate=run_elevated_script, elevation_check=None):
        self.os_key = os_key
        self._elevate = elevate
        self._needs = elevation_check

    def run(self, plan: Plan, log: LogCallback | None = None, progress: ProgressCallback | None = None) -> Result:
        log = log or (lambda _m: None)
        progress = progress or (lambda _d, _t: None)
        result = Result()
        total = len(plan.ops)
        if not total:
            log("Nothing to do.")
            progress(1, 1)
            return result

        cache: dict = {}
        needs = self._needs or (lambda op: _op_needs_elevation(op, cache))
        local, elevated = [], []
        for op in plan.ops:
            (elevated if needs(op) else local).append(op)

        # Elevated steps first: they're usually app-folder files, and if the
        # user cancels the password prompt we stop before touching the profile.
        if elevated:
            log("Some steps need administrator rights:")
            for op in elevated:
                log(f"  {op.describe()}")
            staging = Path(tempfile.mkdtemp(prefix="fti-stage-"))
            try:
                ops = [_stage_text(o, staging) if o.kind == "write_text" else o for o in elevated]
                script = windows_script(ops) if self.os_key == "windows" else posix_script(ops)
                code, output = self._elevate(script, self.os_key)
            finally:
                shutil.rmtree(staging, ignore_errors=True)
            if output:
                log(output)
            if code != 0:
                result.ok = False
                result.errors.append(
                    "Administrator step failed or was cancelled "
                    f"(exit code {code}). Nothing else was changed."
                )
                _log.warning("Elevated script failed (%s): %s", code, output)
                log(result.errors[-1])
                return result
            result.done += len(elevated)
            progress(result.done, total)

        for i, op in enumerate(local):
            log(op.describe())
            try:
                run_local(op)
            except OSError as exc:
                # Stop here: carrying on (as the old app did) could write
                # user.js or the theme record for a half-copied theme.
                result.ok = False
                result.errors.append(f"{op.describe()}: {exc}")
                _log.error("%s failed: %s", op.describe(), exc)
                log(f"  Error: {exc}")
                skipped = len(local) - i - 1
                if skipped:
                    log(f"Stopped. {skipped} remaining step(s) were not run.")
                break
            result.done += 1
            progress(result.done, total)

        if result.ok:
            log("All operations completed.")
        return result
