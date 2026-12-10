"""Tests for the just check."""

from __future__ import annotations

from win_dev_doctor.checks import just_tool
from win_dev_doctor.models import Status

VERSION = "just 1.40.0"


def test_missing_just_is_information(monkeypatch) -> None:
    monkeypatch.setattr(just_tool.shutil, "which", lambda binary: None)

    result = just_tool.JustCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary


def test_installed_just_reports_version(monkeypatch) -> None:
    monkeypatch.setattr(just_tool.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(just_tool, "_just_version", lambda executable: VERSION)

    result = just_tool.JustCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(just_tool.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(just_tool, "_just_version", lambda executable: None)

    result = just_tool.JustCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary


def test_version_runs_the_executable_found_on_path(monkeypatch) -> None:
    # npm installs just as a just.cmd shim, which subprocess only starts by its
    # full path.
    calls = []

    class Proc:
        returncode = 0
        stdout = f"{VERSION}\nadditional details\n"
        stderr = ""

    def run(args, **kwargs):
        calls.append(args)
        return Proc()

    monkeypatch.setattr(just_tool.subprocess, "run", run)

    assert just_tool._just_version(r"C:\npm\just.CMD") == VERSION
    assert calls == [[r"C:\npm\just.CMD", "--version"]]


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(just_tool.subprocess, "run", lambda *args, **kwargs: Proc())

    assert just_tool._just_version("just") is None


def test_version_is_none_on_empty_output(monkeypatch) -> None:
    class Proc:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(just_tool.subprocess, "run", lambda *args, **kwargs: Proc())

    assert just_tool._just_version("just") is None


def test_version_is_none_when_just_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(just_tool.subprocess, "run", fail)

    assert just_tool._just_version("just") is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "just" in {check.id for check in discover_checks()}
