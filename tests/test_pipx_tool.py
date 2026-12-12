"""Tests for the pipx check."""

from __future__ import annotations

import os

import pytest

from win_dev_doctor.checks import pipx_tool
from win_dev_doctor.models import Status

VERSION = "1.7.1"


def test_missing_pipx_is_information(monkeypatch) -> None:
    monkeypatch.setattr(pipx_tool.shutil, "which", lambda binary: None)

    result = pipx_tool.PipxCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary


@pytest.mark.parametrize("on_path", [True, False])
def test_installed_pipx_reports_version_and_app_path(monkeypatch, tmp_path, on_path) -> None:
    monkeypatch.setattr(pipx_tool.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(pipx_tool, "_pipx_version", lambda: VERSION)
    app_dir = tmp_path / "custom pipx bins"

    def probe(command, args):
        assert command == "pipx"
        assert args == ["/usr/bin/pipx", "environment", "--value", "PIPX_BIN_DIR"]
        return str(app_dir)

    monkeypatch.setattr(pipx_tool, "_probe_tool", probe)
    entry = f'"{app_dir}{os.sep}"' if on_path else str(tmp_path / "custom pipx bins backup")
    monkeypatch.setenv("PATH", entry)
    result = pipx_tool.PipxCheck().run()
    assert result.status is (Status.OK if on_path else Status.WARN)
    assert VERSION in result.summary


def test_unavailable_app_directory_keeps_the_reported_version(monkeypatch) -> None:
    monkeypatch.setattr(pipx_tool.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(pipx_tool, "_pipx_version", lambda: VERSION)
    monkeypatch.setattr(pipx_tool, "_probe_tool", lambda *args: None)
    result = pipx_tool.PipxCheck().run()
    assert result.status is Status.OK
    assert VERSION in result.summary
    assert result.details == ["Could not determine the pipx app directory"]


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(pipx_tool.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(pipx_tool, "_pipx_version", lambda: None)

    result = pipx_tool.PipxCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary


def test_version_reads_first_output_line(monkeypatch) -> None:
    class Proc:
        returncode = 0
        stdout = f"{VERSION}\n"
        stderr = ""

    monkeypatch.setattr(pipx_tool.subprocess, "run", lambda *args, **kwargs: Proc())

    assert pipx_tool._pipx_version() == VERSION


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(pipx_tool.subprocess, "run", lambda *args, **kwargs: Proc())

    assert pipx_tool._pipx_version() is None


def test_version_is_none_when_pipx_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(pipx_tool.subprocess, "run", fail)

    assert pipx_tool._pipx_version() is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "pipx" in {check.id for check in discover_checks()}
