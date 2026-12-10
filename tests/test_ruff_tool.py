"""Tests for the Ruff check."""

from __future__ import annotations

from win_dev_doctor.checks import ruff_tool
from win_dev_doctor.models import Status

VERSION = "ruff 0.8.4"


def test_missing_ruff_is_information(monkeypatch) -> None:
    monkeypatch.setattr(ruff_tool.shutil, "which", lambda binary: None)

    result = ruff_tool.RuffCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary


def test_installed_ruff_reports_version(monkeypatch) -> None:
    monkeypatch.setattr(
        ruff_tool.shutil,
        "which",
        lambda binary: f"/usr/bin/{binary}",
    )
    monkeypatch.setattr(ruff_tool, "_ruff_version", lambda: VERSION)

    result = ruff_tool.RuffCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(
        ruff_tool.shutil,
        "which",
        lambda binary: f"/usr/bin/{binary}",
    )
    monkeypatch.setattr(ruff_tool, "_ruff_version", lambda: None)

    result = ruff_tool.RuffCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary


def test_version_reads_first_output_line(monkeypatch) -> None:
    class Proc:
        returncode = 0
        stdout = f"{VERSION}\n"
        stderr = ""

    monkeypatch.setattr(
        ruff_tool.subprocess,
        "run",
        lambda *args, **kwargs: Proc(),
    )

    assert ruff_tool._ruff_version() == VERSION


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(
        ruff_tool.subprocess,
        "run",
        lambda *args, **kwargs: Proc(),
    )

    assert ruff_tool._ruff_version() is None


def test_version_is_none_when_ruff_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(ruff_tool.subprocess, "run", fail)

    assert ruff_tool._ruff_version() is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "ruff" in {check.id for check in discover_checks()}
