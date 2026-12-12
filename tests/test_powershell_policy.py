"""Tests for the read-only PowerShell policy probe."""

from __future__ import annotations

import subprocess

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
    monkeypatch.setattr(powershell_policy, "_profile_details", lambda _: ("No profile", False))
    assert powershell_policy.PowerShellPolicyCheck().run().status is status


@pytest.mark.parametrize("profile_size", [None, 128, 64 * 1024, 64 * 1024 + 1024])
def test_current_user_profile_inspection(monkeypatch, tmp_path, profile_size) -> None:
    executable = "C:/tools/powershell.exe"
    profile = tmp_path / "profil-书.ps1"
    if profile_size is not None:
        profile.write_bytes(b"#" * profile_size)

    def run(args, **kwargs):
        assert args[:4] == [executable, "-NoProfile", "-NonInteractive", "-Command"]
        assert "$PROFILE.CurrentUserCurrentHost" in args[4]
        assert kwargs["timeout"] == 3
        return subprocess.CompletedProcess(args, 0, stdout=f"{profile}\n".encode())

    monkeypatch.setattr(powershell_policy.sys, "platform", "win32")
    monkeypatch.setattr(powershell_policy.shutil, "which", {"powershell.exe": executable}.get)
    monkeypatch.setattr(powershell_policy, "_probe_tool", lambda *_: "RemoteSigned")
    monkeypatch.setattr(powershell_policy.subprocess, "run", run)
    result = powershell_policy.PowerShellPolicyCheck().run()
    assert result.status is (Status.WARN if profile_size and profile_size > 64 * 1024 else Status.OK)
    assert "profile" in result.details[0]
    assert str(profile) not in result.details[0]


def test_powershell_check_is_discovered() -> None:
    assert [check.id for check in discover_checks(["powershell-policy"])] == ["powershell-policy"]
