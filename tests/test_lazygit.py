"""Tests for the lazygit check."""

from __future__ import annotations

from win_dev_doctor.checks import lazygit
from win_dev_doctor.models import Status

VERSION_OUTPUT = (
    "commit=22173ce7dd3b29cb1c78dee762666de5b243f0e2, build date=2026-12-02T12:39:36Z, "
    "build source=binaryRelease, version=0.67.0, os=windows, arch=amd64, git version=2.47.3"
)


def test_missing_lazygit_is_information(monkeypatch) -> None:
    monkeypatch.setattr(lazygit.shutil, "which", lambda binary: None)

    result = lazygit.LazygitCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary


def test_installed_lazygit_reports_version(monkeypatch) -> None:
    monkeypatch.setattr(lazygit.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(lazygit, "_lazygit_version", lambda executable: "0.67.0")

    result = lazygit.LazygitCheck().run()

    assert result.status is Status.OK
    assert "0.67.0" in result.summary


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(lazygit.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(lazygit, "_lazygit_version", lambda executable: None)

    result = lazygit.LazygitCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary


def test_version_runs_the_executable_found_on_path(monkeypatch) -> None:
    calls = []

    class Proc:
        returncode = 0
        stdout = f"{VERSION_OUTPUT}\n"
        stderr = ""

    def run(args, **kwargs):
        calls.append(args)
        return Proc()

    monkeypatch.setattr(lazygit.subprocess, "run", run)

    assert lazygit._lazygit_version(r"C:\tools\lazygit.EXE") == "0.67.0"
    assert calls == [[r"C:\tools\lazygit.EXE", "--version"]]


def test_version_ignores_the_git_version_field(monkeypatch) -> None:
    class Proc:
        returncode = 0
        stdout = "commit=abc, git version=2.47.3, version=0.40.2\n"
        stderr = ""

    monkeypatch.setattr(lazygit.subprocess, "run", lambda *args, **kwargs: Proc())

    assert lazygit._lazygit_version("lazygit") == "0.40.2"


def test_version_falls_back_to_first_line(monkeypatch) -> None:
    class Proc:
        returncode = 0
        stdout = "lazygit dev build\nmore\n"
        stderr = ""

    monkeypatch.setattr(lazygit.subprocess, "run", lambda *args, **kwargs: Proc())

    assert lazygit._lazygit_version("lazygit") == "lazygit dev build"


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(lazygit.subprocess, "run", lambda *args, **kwargs: Proc())

    assert lazygit._lazygit_version("lazygit") is None


def test_version_is_none_on_empty_output(monkeypatch) -> None:
    class Proc:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(lazygit.subprocess, "run", lambda *args, **kwargs: Proc())

    assert lazygit._lazygit_version("lazygit") is None


def test_version_is_none_when_lazygit_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(lazygit.subprocess, "run", fail)

    assert lazygit._lazygit_version("lazygit") is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "lazygit" in {check.id for check in discover_checks()}
