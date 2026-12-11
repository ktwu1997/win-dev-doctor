"""Tests for WinGet version and source diagnostics."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import dev_tools, winget
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_skips_non_windows_before_looking_for_winget(monkeypatch) -> None:
    monkeypatch.setattr(winget.sys, "platform", "linux")
    monkeypatch.setattr(winget.shutil, "which", lambda name: pytest.fail(f"unexpected lookup of {name}"))
    assert winget.WinGetCheck().run().status is Status.INFO


def test_reports_missing_winget(monkeypatch) -> None:
    monkeypatch.setattr(winget.sys, "platform", "win32")
    monkeypatch.setattr(winget.shutil, "which", lambda name: None)
    assert winget.WinGetCheck().run().status is Status.INFO


@pytest.mark.parametrize("source_status", [0, 1])
def test_reports_version_and_source_status(monkeypatch, source_status) -> None:
    executable = "C:/tools/winget.exe"
    monkeypatch.setattr(winget.sys, "platform", "win32")
    monkeypatch.setattr(winget.shutil, "which", {"winget": executable}.get)

    def run(args, **kwargs):
        if args == [executable, "--version"]:
            return subprocess.CompletedProcess(args, 0, stdout="v1.12.350\n", stderr="")
        assert args == [executable, "source", "list", "--disable-interactivity"]
        return subprocess.CompletedProcess(
            args, source_status, stdout="A company-internal source\n", stderr=""
        )

    monkeypatch.setattr(dev_tools.subprocess, "run", run)
    result = winget.WinGetCheck().run()
    assert result.status is (Status.OK if source_status == 0 else Status.WARN)
    assert "v1.12.350" in result.summary
    assert "company-internal" not in result.summary


def test_unreadable_version_warns_without_listing_sources(monkeypatch) -> None:
    monkeypatch.setattr(winget.sys, "platform", "win32")
    monkeypatch.setattr(winget.shutil, "which", {"winget": "C:/tools/winget.exe"}.get)

    def probe(name, command):
        assert command[1:] == ["--version"]
        return None

    monkeypatch.setattr(winget, "_probe_tool", probe)
    assert winget.WinGetCheck().run().status is Status.WARN


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["winget"])] == ["winget"]
