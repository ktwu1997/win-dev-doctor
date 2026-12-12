"""Test Windows Time diagnostics without changing or contacting a time server."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import clock_sync
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_skips_non_windows(monkeypatch) -> None:
    monkeypatch.setattr(clock_sync.sys, "platform", "linux")
    monkeypatch.setattr(clock_sync.subprocess, "run", lambda *a, **kw: pytest.fail("unexpected Windows tool"))
    assert clock_sync.ClockSyncCheck().run().status is Status.INFO


@pytest.mark.parametrize(
    ("startup", "state", "status"),
    [
        ("Disabled", "Stopped", Status.WARN),
        ("Manual", "Stopped", Status.INFO),
    ],
)
def test_service_state_is_checked_before_offset(monkeypatch, startup, state, status) -> None:
    monkeypatch.setattr(clock_sync.sys, "platform", "win32")

    def run(args, **options):
        assert args[0] == "powershell"
        assert "Get-Service W32Time" in args[-1]
        return subprocess.CompletedProcess(args, 0, f"{startup}\n{state}\n", "")

    monkeypatch.setattr(clock_sync.subprocess, "run", run)
    assert clock_sync.ClockSyncCheck().run().status is status


@pytest.mark.parametrize(
    ("output", "status"),
    [
        ("Phase Offset: -5.1s\n", Status.WARN),
        ("Phase Offset: 5,0s\n", Status.OK),
        ("Abweichung nicht verfügbar\n", Status.INFO),
    ],
)
def test_verifies_a_reported_offset(monkeypatch, output, status) -> None:
    monkeypatch.setattr(clock_sync.sys, "platform", "win32")

    def run(args, **options):
        if args[0] == "powershell":
            return subprocess.CompletedProcess(args, 0, "Automatic\nRunning\n", "")
        assert args == ["w32tm", "/query", "/status", "/verbose"]
        return subprocess.CompletedProcess(args, 0, output, "")

    monkeypatch.setattr(clock_sync.subprocess, "run", run)
    assert clock_sync.ClockSyncCheck().run().status is status


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["clock-sync"])] == ["clock-sync"]
