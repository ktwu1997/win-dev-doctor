"""Test discovery and both versions of the replacement for ls."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import eza
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


@pytest.mark.parametrize(
    "available, expected, banner, version",
    [
        ({"eza", "exa"}, "eza", "eza - A modern replacement for ls", "v0.23.2"),
        ({"exa"}, "exa", "exa - list files on the command-line", "v0.10.1"),
    ],
)
def test_eza_is_preferred_and_exa_is_supported(monkeypatch, available, expected, banner, version) -> None:
    monkeypatch.setattr(
        eza.shutil, "which", lambda name: f"C:/Tools/{name}.exe" if name in available else None
    )

    def run(command, **kwargs):
        assert command == [f"C:/Tools/{expected}.exe", "--version"]
        return subprocess.CompletedProcess(command, 0, stdout=f"{banner}\n{version} [+git]\n", stderr="")

    monkeypatch.setattr(eza.subprocess, "run", run)
    result = eza.EzaCheck().run()
    assert result.status is Status.OK
    assert result.summary == f"{expected} is installed ({version})"


def test_eza_missing_is_information(monkeypatch) -> None:
    monkeypatch.setattr(eza.shutil, "which", lambda tool: None)
    assert eza.EzaCheck().run().status is Status.INFO


def test_eza_without_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(eza.shutil, "which", lambda tool: "C:/Tools/eza.exe")
    monkeypatch.setattr(
        eza.subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, 0, stdout="banner", stderr=""),
    )
    assert eza.EzaCheck().run().status is Status.WARN


def test_eza_check_is_discovered() -> None:
    assert [check.id for check in discover_checks(["eza"])] == ["eza"]
