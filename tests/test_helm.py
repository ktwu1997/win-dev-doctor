"""Tests for the Helm availability and version check."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import helm
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks

EXECUTABLE = r"C:\Tools\helm.exe"
COMMAND = [EXECUTABLE, "version", "--short"]
VERSION = "v3.18.0+g1234567"


def test_missing_executable_does_not_run_a_command(monkeypatch) -> None:
    monkeypatch.setattr(helm.shutil, "which", lambda name: None)
    monkeypatch.setattr(helm.subprocess, "run", lambda *args, **kwargs: pytest.fail("unexpected process"))

    result = helm.HelmCheck().run()

    assert result.status is Status.INFO
    assert "PATH" in result.summary


@pytest.mark.parametrize("stdout, stderr", [(VERSION + "\nextra line", ""), ("", VERSION)])
def test_reports_version_from_resolved_executable(monkeypatch, stdout, stderr) -> None:
    def find(binary):
        assert binary == "helm"
        return EXECUTABLE

    def run(command, **kwargs):
        assert command == COMMAND
        assert kwargs["timeout"] == 3
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(helm.shutil, "which", find)
    monkeypatch.setattr(helm.subprocess, "run", run)

    result = helm.HelmCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary
    assert "extra line" not in result.summary


@pytest.mark.parametrize("returncode, output", [(1, "command failed"), (0, "  ")])
def test_unsuccessful_version_warns(monkeypatch, returncode, output) -> None:
    monkeypatch.setattr(helm.shutil, "which", lambda name: EXECUTABLE)
    monkeypatch.setattr(
        helm.subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, returncode, stdout=output, stderr=""),
    )

    assert helm.HelmCheck().run().status is Status.WARN


def test_timeout_warns(monkeypatch) -> None:
    def time_out(command, **kwargs):
        raise subprocess.TimeoutExpired(command, timeout=kwargs["timeout"])

    monkeypatch.setattr(helm.shutil, "which", lambda name: EXECUTABLE)
    monkeypatch.setattr(helm.subprocess, "run", time_out)

    assert helm.HelmCheck().run().status is Status.WARN


def test_check_is_discoverable() -> None:
    assert [check.id for check in discover_checks(["helm"])] == ["helm"]
