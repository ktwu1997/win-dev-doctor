"""Tests for Homebrew on macOS and Linux without invoking brew."""

from __future__ import annotations

import os

import pytest

from win_dev_doctor.checks import homebrew
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_skips_windows_without_looking_up_homebrew(monkeypatch) -> None:
    monkeypatch.setattr(homebrew.sys, "platform", "win32")
    monkeypatch.setattr(homebrew.shutil, "which", lambda command: pytest.fail("unexpected lookup"))
    assert homebrew.HomebrewCheck().run().status is Status.INFO


@pytest.mark.parametrize(("platform", "on_path"), [("darwin", True), ("linux", False)])
def test_checks_bin_for_reported_prefix(monkeypatch, tmp_path, platform, on_path) -> None:
    monkeypatch.setattr(homebrew.sys, "platform", platform)
    executable = str(tmp_path / "existing" / "brew")
    prefix = tmp_path / "custom prefix"
    entry = f"{prefix / 'bin'}{os.sep}" if on_path else str(prefix / "bin2")
    monkeypatch.setenv("PATH", entry)
    monkeypatch.setattr(homebrew.shutil, "which", {"brew": executable}.get)

    def probe(name, command):
        assert name == "brew"
        assert command == [executable, "--prefix"]
        return str(prefix)

    monkeypatch.setattr(homebrew, "_probe_tool", probe)
    assert homebrew.HomebrewCheck().run().status is (Status.OK if on_path else Status.WARN)


def test_absent_brew_is_informational(monkeypatch) -> None:
    monkeypatch.setattr(homebrew.sys, "platform", "darwin")
    monkeypatch.setattr(homebrew.shutil, "which", lambda command: None)
    assert homebrew.HomebrewCheck().run().status is Status.INFO


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["homebrew"])] == ["homebrew"]
