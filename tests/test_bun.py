"""Tests for the Bun runtime check."""

from __future__ import annotations

import os
from pathlib import Path

from win_dev_doctor.checks import bun
from win_dev_doctor.models import Status

VERSION = "1.1.38"


def _bun_install(tmp_path: Path, monkeypatch, *, create_bin: bool = True) -> Path:
    root = tmp_path / ".bun"
    if create_bin:
        (root / "bin").mkdir(parents=True)
    monkeypatch.setenv("BUN_INSTALL", str(root))
    return root / "bin"


def _which(path: str | None):
    return lambda binary: path if binary == "bun" else None


def test_absent_bun_is_information(tmp_path: Path, monkeypatch) -> None:
    _bun_install(tmp_path, monkeypatch, create_bin=False)
    monkeypatch.setattr(bun.shutil, "which", _which(None))
    monkeypatch.setenv("PATH", str(tmp_path / "other"))

    result = bun.BunCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary
    assert "bun.sh" in (result.fix_hint or "")


def test_empty_bun_bin_without_bun_is_information(tmp_path: Path, monkeypatch) -> None:
    _bun_install(tmp_path, monkeypatch)
    monkeypatch.setattr(bun.shutil, "which", _which(None))
    monkeypatch.setenv("PATH", str(tmp_path / "other"))

    assert bun.BunCheck().run().status is Status.INFO


def test_installed_but_bun_bin_not_on_path_warns(tmp_path: Path, monkeypatch) -> None:
    bin_dir = _bun_install(tmp_path, monkeypatch)
    (bin_dir / "bun.exe").write_text("")
    monkeypatch.setattr(bun.shutil, "which", _which(None))
    monkeypatch.setenv("PATH", str(tmp_path / "other"))

    result = bun.BunCheck().run()

    assert result.status is Status.WARN
    assert str(bin_dir) in result.summary
    assert str(bin_dir) in (result.fix_hint or "")


def test_bun_with_bun_bin_on_path_is_ok(tmp_path: Path, monkeypatch) -> None:
    bin_dir = _bun_install(tmp_path, monkeypatch)
    monkeypatch.setattr(bun.shutil, "which", _which(str(bin_dir / "bun.exe")))
    monkeypatch.setattr(bun, "_bun_version", lambda executable: VERSION)
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path / "other"), str(bin_dir)]))

    result = bun.BunCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary
    assert f"Bun bin: {bin_dir}" in result.details


def test_bun_bin_on_path_matches_quoted_entry_with_trailing_separator(tmp_path: Path, monkeypatch) -> None:
    bin_dir = _bun_install(tmp_path, monkeypatch)
    monkeypatch.setattr(bun.shutil, "which", _which(str(bin_dir / "bun.exe")))
    monkeypatch.setattr(bun, "_bun_version", lambda executable: VERSION)
    monkeypatch.setenv("PATH", f'"{bin_dir}{os.sep}"')

    assert bun.BunCheck().run().status is Status.OK


def test_bun_from_other_installer_without_bun_bin_is_ok(tmp_path: Path, monkeypatch) -> None:
    _bun_install(tmp_path, monkeypatch, create_bin=False)
    monkeypatch.setattr(bun.shutil, "which", _which(str(tmp_path / "scoop" / "bun.exe")))
    monkeypatch.setattr(bun, "_bun_version", lambda executable: VERSION)
    monkeypatch.setenv("PATH", str(tmp_path / "scoop"))

    result = bun.BunCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary


def test_bun_bin_missing_from_path_warns_when_bun_runs(tmp_path: Path, monkeypatch) -> None:
    # Bun from another installer still puts `bun add -g` binaries in ~/.bun/bin.
    bin_dir = _bun_install(tmp_path, monkeypatch)
    monkeypatch.setattr(bun.shutil, "which", _which(str(tmp_path / "scoop" / "bun.exe")))
    monkeypatch.setattr(bun, "_bun_version", lambda executable: VERSION)
    monkeypatch.setenv("PATH", str(tmp_path / "scoop"))

    result = bun.BunCheck().run()

    assert result.status is Status.WARN
    assert str(bin_dir) in result.summary
    assert f"Missing PATH entry: {bin_dir}" in result.details


def test_unreadable_version_warns(tmp_path: Path, monkeypatch) -> None:
    bin_dir = _bun_install(tmp_path, monkeypatch)
    monkeypatch.setattr(bun.shutil, "which", _which(str(bin_dir / "bun.exe")))
    monkeypatch.setattr(bun, "_bun_version", lambda executable: None)
    monkeypatch.setenv("PATH", str(bin_dir))

    result = bun.BunCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary


def test_bun_install_defaults_to_home(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("BUN_INSTALL", raising=False)
    monkeypatch.setattr(bun.Path, "home", lambda: tmp_path)

    assert bun.bun_bin_dir() == tmp_path / ".bun" / "bin"


def test_blank_bun_install_uses_default(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BUN_INSTALL", "  ")
    monkeypatch.setattr(bun.Path, "home", lambda: tmp_path)

    assert bun.bun_bin_dir() == tmp_path / ".bun" / "bin"


def test_version_runs_the_executable_found_on_path(monkeypatch) -> None:
    calls = []

    class Proc:
        returncode = 0
        stdout = f"{VERSION}\n"
        stderr = ""

    def run(args, **kwargs):
        calls.append(args)
        return Proc()

    monkeypatch.setattr(bun.subprocess, "run", run)

    assert bun._bun_version(r"C:\Users\dev\.bun\bin\bun.exe") == VERSION
    assert calls == [[r"C:\Users\dev\.bun\bin\bun.exe", "--version"]]


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(bun.subprocess, "run", lambda *args, **kwargs: Proc())

    assert bun._bun_version("bun") is None


def test_version_is_none_when_bun_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(bun.subprocess, "run", fail)

    assert bun._bun_version("bun") is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "bun" in {check.id for check in discover_checks()}
