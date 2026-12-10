"""Tests for the Corepack check."""

from __future__ import annotations

from win_dev_doctor.checks import corepack
from win_dev_doctor.models import Status

VERSION = "0.31.0"


def test_missing_corepack_is_information(monkeypatch) -> None:
    monkeypatch.setattr(corepack.shutil, "which", lambda binary: None)

    result = corepack.CorepackCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary


def test_installed_corepack_reports_version(monkeypatch) -> None:
    monkeypatch.setattr(
        corepack.shutil,
        "which",
        lambda binary: f"/usr/bin/{binary}",
    )
    monkeypatch.setattr(corepack, "_corepack_version", lambda executable: VERSION)

    result = corepack.CorepackCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(
        corepack.shutil,
        "which",
        lambda binary: f"/usr/bin/{binary}",
    )
    monkeypatch.setattr(corepack, "_corepack_version", lambda executable: None)

    result = corepack.CorepackCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary


def test_version_runs_the_executable_found_on_path(monkeypatch) -> None:
    # On Windows, corepack is a corepack.cmd shim, which subprocess only starts
    # by its full path.
    calls = []

    class Proc:
        returncode = 0
        stdout = f"{VERSION}\n"
        stderr = ""

    def run(args, **kwargs):
        calls.append(args)
        return Proc()

    monkeypatch.setattr(corepack.subprocess, "run", run)

    assert corepack._corepack_version(r"C:\nodejs\corepack.CMD") == VERSION
    assert calls == [[r"C:\nodejs\corepack.CMD", "--version"]]


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(
        corepack.subprocess,
        "run",
        lambda *args, **kwargs: Proc(),
    )

    assert corepack._corepack_version("corepack") is None


def test_version_is_none_when_corepack_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(corepack.subprocess, "run", fail)

    assert corepack._corepack_version("corepack") is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "corepack" in {check.id for check in discover_checks()}
