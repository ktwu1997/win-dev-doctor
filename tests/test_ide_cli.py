"""Tests for detecting editor commands without starting the editor."""

from __future__ import annotations

import pytest

from win_dev_doctor.checks import ide_cli
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_non_windows_reports_launchers_without_checking_install_folders(monkeypatch) -> None:
    monkeypatch.setattr(ide_cli.sys, "platform", "linux")
    monkeypatch.setattr(
        ide_cli, "_windows_install_roots", lambda: pytest.fail("unexpected Windows folder lookup")
    )
    monkeypatch.setattr(ide_cli.shutil, "which", {"zed": "/usr/bin/zed"}.get)
    result = ide_cli.IdeCliCheck().run()
    assert result.status is Status.OK
    assert result.details == ["zed: on PATH"]


@pytest.mark.parametrize("on_path", [True, False])
def test_windows_user_install_reports_missing_launcher_only_when_needed(
    monkeypatch, tmp_path, on_path
) -> None:
    monkeypatch.setattr(ide_cli.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("PROGRAMFILES", raising=False)
    monkeypatch.delenv("PROGRAMFILES(X86)", raising=False)
    executable = tmp_path / "Programs" / "Microsoft VS Code" / "Code.exe"
    executable.parent.mkdir(parents=True)
    executable.touch()
    paths = {"code": str(executable)} if on_path else {}
    monkeypatch.setattr(ide_cli.shutil, "which", paths.get)
    result = ide_cli.IdeCliCheck().run()
    assert result.status is (Status.OK if on_path else Status.WARN)
    assert result.details == [
        "code: on PATH" if on_path else "Visual Studio Code: installed, but code is missing from PATH"
    ]


def test_leftover_directory_without_program_is_informational(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(ide_cli.sys, "platform", "win32")
    monkeypatch.setattr(ide_cli, "_windows_install_roots", lambda: {tmp_path})
    monkeypatch.setattr(ide_cli.shutil, "which", lambda command: None)
    (tmp_path / "Cursor").mkdir()
    assert ide_cli.IdeCliCheck().run().status is Status.INFO


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["ide-cli"])] == ["ide-cli"]
