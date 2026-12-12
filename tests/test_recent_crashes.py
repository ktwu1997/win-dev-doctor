"""Test opt-in crash log diagnostics against XML fixtures."""

from __future__ import annotations

import json
import subprocess

import pytest
from typer.testing import CliRunner

from win_dev_doctor.checks import recent_crashes
from win_dev_doctor.cli import app
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_crash_scan_is_opt_in() -> None:
    assert "recent-crashes" not in {check.id for check in discover_checks()}
    assert "recent-crashes" in {check.id for check in discover_checks(include_deep=True)}
    assert [check.id for check in discover_checks(["recent-crashes"])] == ["recent-crashes"]


def test_deep_check_reports_only_named_tools_and_counts(monkeypatch) -> None:
    monkeypatch.setattr(recent_crashes.sys, "platform", "win32")
    events = """<Events>
      <Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
        <EventData><Data Name="AppName">C:\\Fixtures\\Python.EXE</Data></EventData>
      </Event>
      <Event><EventData><Data Name="AppName">node.exe</Data></EventData></Event>
      <Event><EventData><Data Name="AppName">unrelated.exe</Data></EventData></Event>
      <Event><EventData><Data Name="AppName">node.exe</Data></EventData></Event>
    </Events>""".encode("utf-16")

    def run(command, **options):
        assert command[:3] == ["wevtutil", "qe", "Application"]
        assert "86400000" in command[3]
        assert "/c:200" in command
        return subprocess.CompletedProcess(command, 0, events, b"")

    monkeypatch.setattr(recent_crashes.subprocess, "run", run)
    result = CliRunner().invoke(app, ["check", "--deep", "--only", "recent-crashes", "--json"])
    assert result.exit_code == 0
    report = json.loads(result.output)[0]
    assert report["status"] == "warn"
    assert report["details"] == ["node.exe: 2", "python.exe: 1"]
    assert "Fixtures" not in result.output


@pytest.mark.parametrize(("output", "status"), [(b"<Events/>", Status.OK), (b"not XML", Status.INFO)])
def test_absent_or_unreadable_events(monkeypatch, output, status) -> None:
    monkeypatch.setattr(recent_crashes.sys, "platform", "win32")
    monkeypatch.setattr(
        recent_crashes.subprocess,
        "run",
        lambda command, **options: subprocess.CompletedProcess(command, 0, output, b""),
    )
    assert recent_crashes.RecentCrashesCheck().run().status is status
