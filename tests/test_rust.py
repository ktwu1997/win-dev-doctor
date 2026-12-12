"""Tests for the Rust / Cargo toolchain check."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from win_dev_doctor.checks import rust
from win_dev_doctor.models import Status

RUSTC = "rustc 1.83.0 (90b35a623 2024-11-26)"
CARGO = "cargo 1.83.0 (5ffbef321 2024-10-29)"


def _cargo_home(tmp_path: Path, monkeypatch, *, create_bin: bool = True) -> Path:
    home = tmp_path / ".cargo"
    if create_bin:
        (home / "bin").mkdir(parents=True)
    monkeypatch.setenv("CARGO_HOME", str(home))
    return home / "bin"


def _which(*present: str):
    return lambda binary: f"/fake/{binary}" if binary in present else None


def _versions(monkeypatch, rustc: str | None = RUSTC, cargo: str | None = CARGO) -> None:
    monkeypatch.setattr(rust, "_tool_version", lambda binary: {"rustc": rustc, "cargo": cargo}[binary])


def test_absent_rust_is_information(tmp_path: Path, monkeypatch) -> None:
    _cargo_home(tmp_path, monkeypatch, create_bin=False)
    monkeypatch.setattr(rust.shutil, "which", _which())
    monkeypatch.setenv("PATH", str(tmp_path / "other"))

    result = rust.RustCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary
    assert "rustup.rs" in (result.fix_hint or "")


def test_installed_but_cargo_bin_not_on_path_warns(tmp_path: Path, monkeypatch) -> None:
    bin_dir = _cargo_home(tmp_path, monkeypatch)
    (bin_dir / "cargo.exe").write_text("")
    monkeypatch.setattr(rust.shutil, "which", _which())
    monkeypatch.setenv("PATH", str(tmp_path / "other"))

    result = rust.RustCheck().run()

    assert result.status is Status.WARN
    assert str(bin_dir) in result.summary
    assert str(bin_dir) in (result.fix_hint or "")


def test_rust_with_cargo_bin_on_path_is_ok(tmp_path: Path, monkeypatch) -> None:
    bin_dir = _cargo_home(tmp_path, monkeypatch)
    monkeypatch.setattr(rust.shutil, "which", _which("rustc", "cargo"))
    _versions(monkeypatch)
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path / "other"), str(bin_dir)]))

    result = rust.RustCheck().run()

    assert result.status is Status.OK
    assert "rustc 1.83.0" in result.summary
    assert "cargo 1.83.0" in result.summary
    assert f"Cargo bin: {bin_dir}" in result.details


def test_existing_cargo_bin_missing_from_path_warns(tmp_path: Path, monkeypatch) -> None:
    bin_dir = _cargo_home(tmp_path, monkeypatch)
    monkeypatch.setattr(rust.shutil, "which", _which("rustc", "cargo"))
    _versions(monkeypatch)
    monkeypatch.setenv("PATH", str(tmp_path / "other"))

    result = rust.RustCheck().run()

    assert result.status is Status.WARN
    assert "cargo install" in result.summary
    assert f"Missing PATH entry: {bin_dir}" in result.details
    assert str(bin_dir) in (result.fix_hint or "")


def test_distro_rust_without_cargo_bin_dir_is_ok(tmp_path: Path, monkeypatch) -> None:
    _cargo_home(tmp_path, monkeypatch, create_bin=False)
    monkeypatch.setattr(rust.shutil, "which", _which("rustc", "cargo"))
    _versions(monkeypatch)
    monkeypatch.setenv("PATH", str(tmp_path / "other"))

    assert rust.RustCheck().run().status is Status.OK


def test_partial_toolchain_warns(tmp_path: Path, monkeypatch) -> None:
    _cargo_home(tmp_path, monkeypatch)
    monkeypatch.setattr(rust.shutil, "which", _which("rustc"))

    result = rust.RustCheck().run()

    assert result.status is Status.WARN
    assert "`cargo`" in result.summary


def test_unreadable_version_warns(tmp_path: Path, monkeypatch) -> None:
    _cargo_home(tmp_path, monkeypatch)
    monkeypatch.setattr(rust.shutil, "which", _which("rustc", "cargo"))
    _versions(monkeypatch, rustc=None)

    result = rust.RustCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary
    assert "rustup default stable" in (result.fix_hint or "")


def _rustup(monkeypatch, toolchain: str | None, *, returncode: int = 0) -> list[list[str]]:
    calls: list[list[str]] = []

    def fake_run(args, **kwargs):
        calls.append(list(args))
        assert args == ["rustup", "show", "active-toolchain"]
        return subprocess.CompletedProcess(args, returncode, stdout=toolchain or "", stderr="")

    monkeypatch.setattr(rust.subprocess, "run", fake_run)
    return calls


def _ok_rust_with_rustup(tmp_path: Path, monkeypatch) -> None:
    bin_dir = _cargo_home(tmp_path, monkeypatch)
    monkeypatch.setattr(rust.shutil, "which", _which("rustc", "cargo", "rustup"))
    _versions(monkeypatch)
    monkeypatch.setenv("PATH", str(bin_dir))


@pytest.mark.parametrize(
    "toolchain",
    [
        "stable-x86_64-pc-windows-msvc (default)",
        "stable-aarch64-pc-windows-msvc (default)",
        "nightly-2024-11-01-i686-pc-windows-msvc (overridden by '/work/rust-toolchain.toml')",
        "stable-x86_64-unknown-linux-gnu (default)",
    ],
)
def test_non_windows_gnu_active_toolchain_is_ok(tmp_path: Path, monkeypatch, toolchain: str) -> None:
    _ok_rust_with_rustup(tmp_path, monkeypatch)
    calls = _rustup(monkeypatch, toolchain + "\n")

    result = rust.RustCheck().run()

    assert calls == [["rustup", "show", "active-toolchain"]]
    assert result.status is Status.OK
    assert f"Active toolchain: {toolchain.split()[0]}" in result.details


@pytest.mark.parametrize(
    ("toolchain", "msvc_toolchain"),
    [
        ("stable-x86_64-pc-windows-gnu (default)", "stable-x86_64-pc-windows-msvc"),
        (
            "nightly-2024-11-01-aarch64-pc-windows-gnullvm (default)",
            "nightly-2024-11-01-aarch64-pc-windows-msvc",
        ),
    ],
)
def test_windows_gnu_active_toolchain_warns(
    tmp_path: Path, monkeypatch, toolchain: str, msvc_toolchain: str
) -> None:
    _ok_rust_with_rustup(tmp_path, monkeypatch)
    _rustup(monkeypatch, toolchain + "\n")

    result = rust.RustCheck().run()

    assert result.status is Status.WARN
    assert "not MSVC" in result.summary
    assert f"Active toolchain: {toolchain.split()[0]}" in result.details
    assert f"rustup default {msvc_toolchain}" in (result.fix_hint or "")


def test_unreadable_active_toolchain_keeps_ok(tmp_path: Path, monkeypatch) -> None:
    _ok_rust_with_rustup(tmp_path, monkeypatch)
    _rustup(monkeypatch, None, returncode=1)

    result = rust.RustCheck().run()

    assert result.status is Status.OK
    assert not any(line.startswith("Active toolchain") for line in result.details)


def test_without_rustup_active_toolchain_is_not_queried(tmp_path: Path, monkeypatch) -> None:
    bin_dir = _cargo_home(tmp_path, monkeypatch)
    monkeypatch.setattr(rust.shutil, "which", _which("rustc", "cargo"))
    _versions(monkeypatch)
    monkeypatch.setenv("PATH", str(bin_dir))
    calls = _rustup(monkeypatch, "stable-x86_64-pc-windows-gnu (default)\n")

    result = rust.RustCheck().run()

    assert calls == []
    assert result.status is Status.OK


def test_cargo_bin_dir_defaults_to_home(monkeypatch) -> None:
    monkeypatch.delenv("CARGO_HOME", raising=False)
    assert rust.cargo_bin_dir() == Path.home() / ".cargo" / "bin"


def test_is_on_path_ignores_quotes_and_trailing_separators(tmp_path: Path) -> None:
    folder = tmp_path / ".cargo" / "bin"
    path_value = os.pathsep.join(["", f'"{folder}{os.sep}"', str(tmp_path)])

    assert rust.is_on_path(folder, path_value)
    assert not rust.is_on_path(folder, str(tmp_path))


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "rust" in {check.id for check in discover_checks()}
