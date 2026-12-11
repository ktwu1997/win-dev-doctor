"""Tests for Deno and its command installation path."""

from __future__ import annotations

import os

import pytest

from win_dev_doctor.checks import deno
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_missing_deno_is_informational(monkeypatch) -> None:
    monkeypatch.setattr(deno.shutil, "which", lambda name: None)
    assert deno.DenoCheck().run().status is Status.INFO


@pytest.mark.parametrize(
    "installed, on_path, status",
    [(True, True, Status.OK), (True, False, Status.WARN), (False, False, Status.OK)],
)
def test_global_command_directory(monkeypatch, tmp_path, installed, on_path, status) -> None:
    root = tmp_path / "deno apps"
    folder = root / "bin"
    if installed:
        folder.mkdir(parents=True)
    monkeypatch.setenv("DENO_INSTALL_ROOT", str(root))
    monkeypatch.setenv("PATH", os.pathsep.join([f'"{folder}"' if on_path else "", str(tmp_path)]))
    monkeypatch.setattr(deno.shutil, "which", lambda name: "C:/tools/deno.exe")

    def probe(tool, args):
        assert tool == "deno"
        assert args == ["C:/tools/deno.exe", "--version"]
        return "deno 2.5.0"

    monkeypatch.setattr(deno, "_probe_tool", probe)
    result = deno.DenoCheck().run()
    assert result.status is status
    assert result.details[0] == "deno 2.5.0"
    assert str(folder) in result.details[1]


def test_defaults_to_home_and_warns_if_version_probe_fails(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("DENO_INSTALL_ROOT", raising=False)
    monkeypatch.setattr(deno.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(deno.shutil, "which", lambda name: "C:/tools/deno.exe")
    monkeypatch.setattr(deno, "_probe_tool", lambda *args: None)
    result = deno.DenoCheck().run()
    assert result.status is Status.WARN
    assert str(tmp_path / ".deno" / "bin") in result.details[1]


def test_deno_check_is_discovered() -> None:
    assert [check.id for check in discover_checks(["deno"])] == ["deno"]
