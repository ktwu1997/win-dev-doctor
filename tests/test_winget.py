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
        if args == [executable, "upgrade", "--disable-interactivity"]:
            return subprocess.CompletedProcess(args, 0, stdout=b"No available upgrade found.\n")
        assert args == [executable, "source", "list", "--disable-interactivity"]
        return subprocess.CompletedProcess(
            args, source_status, stdout="A company-internal source\n", stderr=""
        )

    monkeypatch.setattr(dev_tools.subprocess, "run", run)
    result = winget.WinGetCheck().run()
    assert result.status is (Status.OK if source_status == 0 else Status.WARN)
    assert "v1.12.350" in result.summary
    assert "company-internal" not in result.summary


def test_only_developer_package_ids_are_reported(monkeypatch) -> None:
    executable = "C:/tools/winget.exe"
    output = (
        "Nom       Id                    Version    Disponible\n"
        "Git       Git.Git               2.44       2.45\n"
        "uv        astral-sh.uv          0.7        0.8\n"
        "Python    Python.Python.3.13    3.13.1     3.13.2\n"
        "Fake      Git.Git.Other         1          2\n"
        "Git.Git   Local.Private         1          2\n"
    )
    monkeypatch.setattr(winget.sys, "platform", "win32")
    monkeypatch.setattr(winget.shutil, "which", {"winget": executable}.get)
    monkeypatch.setattr(winget, "_probe_tool", lambda *_: "v1.12.350")

    def run(args, **kwargs):
        assert args == [executable, "upgrade", "--disable-interactivity"]
        assert kwargs["timeout"] == 8
        return subprocess.CompletedProcess(args, 0, stdout=output.encode("utf-16"))

    monkeypatch.setattr(winget.subprocess, "run", run)
    result = winget.WinGetCheck().run()
    assert result.status is Status.WARN
    assert "found 3" in result.summary
    assert result.details == [
        "Git.Git: 2.44 → 2.45",
        "astral-sh.uv: 0.7 → 0.8",
        "Python.Python.3.13: 3.13.1 → 3.13.2",
    ]


def test_upgrade_timeout_returns_unknown(monkeypatch) -> None:
    def run(args, **_):
        raise subprocess.TimeoutExpired(args, 8)

    monkeypatch.setattr(winget.subprocess, "run", run)
    assert winget._available_developer_upgrades("winget") is None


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
