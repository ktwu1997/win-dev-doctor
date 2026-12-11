"""Tests for the read-only PowerShell policy probe."""

from __future__ import annotations

import pytest

from win_dev_doctor.checks import powershell_policy
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_non_windows_does_not_probe_shell(monkeypatch) -> None:
    monkeypatch.setattr(powershell_policy.sys, "platform", "linux")
    monkeypatch.setattr(powershell_policy.shutil, "which", lambda name: pytest.fail("unexpected probe"))
    assert powershell_policy.PowerShellPolicyCheck().run().status is Status.INFO


@pytest.mark.parametrize(
    "policy, status", [("Restricted", Status.WARN), ("RemoteSigned", Status.OK), (None, Status.INFO)]
)
def test_effective_policy_and_powershell_7_fallback(monkeypatch, policy, status) -> None:
    path = "C:/Program Files/PowerShell/7/pwsh.exe"
    monkeypatch.setattr(powershell_policy.sys, "platform", "win32")
    monkeypatch.setattr(powershell_policy.shutil, "which", {"pwsh.exe": path}.get)

    def probe(binary, args):
        assert binary == "pwsh.exe"
        assert args == [path, "-NoProfile", "-NonInteractive", "-Command", "Get-ExecutionPolicy"]
        return policy

    monkeypatch.setattr(powershell_policy, "_probe_tool", probe)
    assert powershell_policy.PowerShellPolicyCheck().run().status is status


def test_powershell_check_is_discovered() -> None:
    assert [check.id for check in discover_checks(["powershell-policy"])] == ["powershell-policy"]
