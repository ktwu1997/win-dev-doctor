"""Exercise Windows virtualization status from mocked CIM reports."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import virtualization
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_skips_non_windows(monkeypatch) -> None:
    monkeypatch.setattr(virtualization.sys, "platform", "linux")
    monkeypatch.setattr(
        virtualization.subprocess, "run", lambda *a, **kw: pytest.fail("unexpected PowerShell call")
    )
    assert virtualization.VirtualizationCheck().run().status is Status.INFO


@pytest.mark.parametrize(
    ("output", "status", "summary"),
    [
        ('{"hypervisor":true,"firmware":false}', Status.OK, "running hypervisor"),
        ('{"hypervisor":false,"firmware":true}', Status.INFO, "virtualization is enabled"),
        ('{"hypervisor":false,"firmware":false}', Status.WARN, "virtualization is disabled"),
        ('{"hypervisor":false,"firmware":null}', Status.INFO, "unavailable"),
        ("Invalid output", Status.INFO, "unavailable"),
    ],
)
def test_reports_hypervisor_and_firmware_state(monkeypatch, output, status, summary) -> None:
    monkeypatch.setattr(virtualization.sys, "platform", "win32")

    def run(args, **options):
        assert args[:4] == ["powershell", "-NoProfile", "-NonInteractive", "-Command"]
        assert "Win32_Processor" in args[4] and "Win32_ComputerSystem" in args[4]
        assert options["timeout"] == 8
        return subprocess.CompletedProcess(args, 0, output, "")

    monkeypatch.setattr(virtualization.subprocess, "run", run)
    result = virtualization.VirtualizationCheck().run()
    assert result.status is status
    assert summary in result.summary


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["virtualization"])] == ["virtualization"]
