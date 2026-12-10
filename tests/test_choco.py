"""Tests for the Chocolatey check."""

from __future__ import annotations

import subprocess

from win_dev_doctor.checks import choco
from win_dev_doctor.models import Status

CHOCO_PATH = "C:/ProgramData/chocolatey/bin/choco.exe"


def _windows(monkeypatch) -> None:
    monkeypatch.setattr(choco.sys, "platform", "win32")


def _which(installed: bool):
    return lambda binary: CHOCO_PATH if installed and binary == "choco" else None


def test_non_windows_is_skipped(monkeypatch) -> None:
    monkeypatch.setattr(choco.sys, "platform", "linux")
    monkeypatch.setattr(choco.shutil, "which", _which(True))

    result = choco.ChocoCheck().run()

    assert result.status is Status.INFO
    assert result.summary == "Skipped (Windows-only)"


def test_missing_choco_is_information(monkeypatch) -> None:
    _windows(monkeypatch)
    monkeypatch.setattr(choco.shutil, "which", _which(False))

    result = choco.ChocoCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary
    assert result.fix_hint


def test_installed_choco_reports_version(monkeypatch) -> None:
    _windows(monkeypatch)
    monkeypatch.setattr(choco.shutil, "which", _which(True))
    monkeypatch.setattr(choco, "_choco_version", lambda path: "2.4.3")

    result = choco.ChocoCheck().run()

    assert result.status is Status.OK
    assert "2.4.3" in result.summary


def test_version_runs_the_resolved_path(monkeypatch) -> None:
    calls = []
    _windows(monkeypatch)
    monkeypatch.setattr(choco.shutil, "which", _which(True))
    monkeypatch.setattr(choco, "_choco_version", lambda path: calls.append(path) or "2.4.3")

    choco.ChocoCheck().run()

    assert calls == [CHOCO_PATH]


def test_unreadable_version_warns(monkeypatch) -> None:
    _windows(monkeypatch)
    monkeypatch.setattr(choco.shutil, "which", _which(True))
    monkeypatch.setattr(choco, "_choco_version", lambda path: None)

    result = choco.ChocoCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary
    assert result.fix_hint


def test_version_reads_first_output_line(monkeypatch) -> None:
    seen = {}

    class Proc:
        returncode = 0
        stdout = "2.4.3\r\n"
        stderr = ""

    def run(args, **kwargs):
        seen["args"] = args
        return Proc()

    monkeypatch.setattr(choco.subprocess, "run", run)

    assert choco._choco_version(CHOCO_PATH) == "2.4.3"
    assert seen["args"] == [CHOCO_PATH, "--version"]


def test_version_is_none_on_empty_output(monkeypatch) -> None:
    class Proc:
        returncode = 0
        stdout = "  \n"
        stderr = ""

    monkeypatch.setattr(choco.subprocess, "run", lambda *args, **kwargs: Proc())

    assert choco._choco_version(CHOCO_PATH) is None


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(choco.subprocess, "run", lambda *args, **kwargs: Proc())

    assert choco._choco_version(CHOCO_PATH) is None


def test_version_is_none_when_choco_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(choco.subprocess, "run", fail)

    assert choco._choco_version(CHOCO_PATH) is None


def test_version_is_none_on_timeout(monkeypatch) -> None:
    def hang(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=5)

    monkeypatch.setattr(choco.subprocess, "run", hang)

    assert choco._choco_version(CHOCO_PATH) is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "choco" in {check.id for check in discover_checks()}
