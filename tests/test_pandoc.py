"""Tests for the pandoc check."""

from __future__ import annotations

import subprocess

from win_dev_doctor.checks import pandoc
from win_dev_doctor.models import Status

VERSION = "pandoc 3.5"


def test_missing_pandoc_is_information(monkeypatch) -> None:
    monkeypatch.setattr(pandoc.shutil, "which", lambda binary: None)

    result = pandoc.PandocCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary
    assert "JohnMacFarlane.Pandoc" in result.fix_hint


def test_installed_pandoc_reports_version(monkeypatch) -> None:
    monkeypatch.setattr(pandoc.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(pandoc, "_pandoc_version", lambda: VERSION)

    result = pandoc.PandocCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(pandoc.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(pandoc, "_pandoc_version", lambda: None)

    result = pandoc.PandocCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary


def test_version_reads_first_output_line(monkeypatch) -> None:
    calls = []

    class Proc:
        returncode = 0
        stdout = f"{VERSION}\nFeatures: +server +lua\nScripting engine: Lua 5.4\n"
        stderr = ""

    def run(*args, **kwargs):
        calls.append(args[0])
        return Proc()

    monkeypatch.setattr(pandoc.subprocess, "run", run)

    assert pandoc._pandoc_version() == VERSION
    assert calls == [["pandoc", "--version"]]


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(pandoc.subprocess, "run", lambda *args, **kwargs: Proc())

    assert pandoc._pandoc_version() is None


def test_version_is_none_when_pandoc_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(pandoc.subprocess, "run", fail)

    assert pandoc._pandoc_version() is None


def test_version_is_none_on_timeout(monkeypatch) -> None:
    def hang(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="pandoc", timeout=3)

    monkeypatch.setattr(pandoc.subprocess, "run", hang)

    assert pandoc._pandoc_version() is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "pandoc" in {check.id for check in discover_checks()}
