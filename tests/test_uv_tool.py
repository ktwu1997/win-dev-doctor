"""Tests for the uv availability and version check."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import uv_tool
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks

EXECUTABLE = r"C:\Tools\uv.exe"
COMMAND = [EXECUTABLE, "--version"]
VERSION = "uv 0.11.1"


def test_missing_executable_does_not_run_a_command(monkeypatch) -> None:
    monkeypatch.setattr(uv_tool.shutil, "which", lambda name: None)
    monkeypatch.setattr(uv_tool.subprocess, "run", lambda *args, **kwargs: pytest.fail("unexpected process"))

    result = uv_tool.UvCheck().run()

    assert result.status is Status.INFO
    assert "PATH" in result.summary


@pytest.mark.parametrize("stdout, stderr", [(VERSION + "\nextra line", ""), ("", VERSION)])
def test_reports_version_from_resolved_executable(monkeypatch, stdout, stderr) -> None:
    def find(binary):
        assert binary == "uv"
        return EXECUTABLE

    def run(command, **kwargs):
        assert command == COMMAND
        assert kwargs["timeout"] == 3
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(uv_tool.shutil, "which", find)
    monkeypatch.setattr(uv_tool.subprocess, "run", run)

    result = uv_tool.UvCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary
    assert "extra line" not in result.summary


@pytest.mark.parametrize("returncode, output", [(1, "command failed"), (0, "  ")])
def test_unsuccessful_version_warns(monkeypatch, returncode, output) -> None:
    monkeypatch.setattr(uv_tool.shutil, "which", lambda name: EXECUTABLE)
    monkeypatch.setattr(
        uv_tool.subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, returncode, stdout=output, stderr=""),
    )

    assert uv_tool.UvCheck().run().status is Status.WARN


def test_timeout_warns(monkeypatch) -> None:
    def time_out(command, **kwargs):
        raise subprocess.TimeoutExpired(command, timeout=kwargs["timeout"])

    monkeypatch.setattr(uv_tool.shutil, "which", lambda name: EXECUTABLE)
    monkeypatch.setattr(uv_tool.subprocess, "run", time_out)

    assert uv_tool.UvCheck().run().status is Status.WARN


def test_check_is_discoverable() -> None:
    assert [check.id for check in discover_checks(["uv"])] == ["uv"]
