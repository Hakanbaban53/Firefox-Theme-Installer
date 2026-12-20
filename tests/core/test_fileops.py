"""Plan executor: stops on errors, asks for admin rights once."""

import os

import pytest

from firefox_theme_installer.core.fileops import Executor, Plan, _op_needs_elevation


def test_executor_stops_at_first_error(tmp_path):
    plan = Plan()
    plan.copy_file(tmp_path / "missing.css", tmp_path / "out" / "a.css")  # fails
    plan.write_text(tmp_path / "out" / "user.js", "x")
    lines = []
    result = Executor("linux", elevation_check=lambda op: False).run(plan, log=lines.append)
    assert not result.ok and result.done == 0
    assert not (tmp_path / "out" / "user.js").exists()
    assert any("not run" in line for line in lines)


def test_elevation_check_is_cached_per_folder(tmp_path, monkeypatch):
    calls = []
    import firefox_theme_installer.core.fileops as fo
    monkeypatch.setattr(fo, "needs_elevation", lambda p: calls.append(p) or False)
    cache = {}
    plan = Plan()
    for i in range(5):
        plan.copy_file(tmp_path / "s", tmp_path / "chrome" / f"f{i}")
    for op in plan.ops:
        _op_needs_elevation(op, cache)
    assert len(calls) == 1


@pytest.mark.skipif(os.name == "nt", reason="POSIX quoting")
def test_elevated_paths_are_escaped(monkeypatch):
    import firefox_theme_installer.core.fileops as fo
    seen = {}

    class Proc:
        returncode, stdout, stderr = 0, "", ""

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return Proc()
    monkeypatch.setattr(fo.subprocess, "run", fake_run)
    monkeypatch.setattr(fo.tempfile, "mkstemp", lambda **kw: (os.open(os.devnull, os.O_WRONLY), "/tmp/O'Brien \"x\".sh"))
    monkeypatch.setattr(fo.os, "unlink", lambda p: None)
    fo.run_elevated_script("true", "windows")
    assert "O''Brien" in seen["cmd"][-1]
    fo.run_elevated_script("true", "macos")
    assert '\\"x\\"' in seen["cmd"][-1]
