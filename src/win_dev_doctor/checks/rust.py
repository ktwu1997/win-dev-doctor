"""Check the Rust toolchain (rustc/cargo/rustup ABI), Cargo's bin directory on PATH, and the size
of a shared Cargo target directory."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from win_dev_doctor.checks.caches import directory_size, format_bytes
from win_dev_doctor.models import BaseCheck, CheckResult, Status

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

_INSTALL_HINT = "Install Rust with rustup from https://rustup.rs/ and restart your terminal."
_WINDOWS_GNU = re.compile(r"-pc-windows-gnu(?:llvm)?$")
_TARGET_DIR_WARN_BYTES = 10 * 1024**3


def _tool_version(binary: str) -> str | None:
    try:
        proc = subprocess.run(
            [binary, "--version"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    output = (proc.stdout or proc.stderr).strip()
    return output.splitlines()[0] if output else None


def _active_toolchain() -> str | None:
    """Return the toolchain name from `rustup show active-toolchain`, or None."""
    try:
        proc = subprocess.run(
            ["rustup", "show", "active-toolchain"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    output = (proc.stdout or "").strip()
    return output.split()[0] if output else None


def _cargo_home() -> Path:
    cargo_home = os.environ.get("CARGO_HOME", "").strip()
    return Path(cargo_home).expanduser() if cargo_home else Path.home() / ".cargo"


def cargo_bin_dir() -> Path:
    """Return the Cargo bin directory, honoring CARGO_HOME (default: ~/.cargo/bin)."""
    return _cargo_home() / "bin"


def shared_target_dir() -> Path | None:
    """Return the global Cargo target dir, or None when every project uses its own ./target.

    Follows Cargo's precedence: CARGO_TARGET_DIR, CARGO_BUILD_TARGET_DIR, then `build.target-dir`
    in $CARGO_HOME/config (preferred by Cargo when both exist) or $CARGO_HOME/config.toml.
    """
    for var in ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR"):
        value = os.environ.get(var, "").strip()
        if value:
            return Path(value)
    home = _cargo_home()
    config = next((home / name for name in ("config", "config.toml") if (home / name).is_file()), None)
    if config is None:
        return None
    try:
        with config.open("rb") as file:
            build = tomllib.load(file).get("build")
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    target = build.get("target-dir") if isinstance(build, dict) else None
    if not isinstance(target, str) or not target.strip():
        return None
    # Cargo resolves relative config paths against the parent of the folder holding the config file.
    return home.parent / target


def is_on_path(folder: Path, path_value: str) -> bool:
    """Return True when `folder` appears in a PATH string (case/separator-insensitive)."""
    target = os.path.normcase(os.path.normpath(str(folder)))
    return any(
        os.path.normcase(os.path.normpath(os.path.expanduser(entry.strip().strip('"')))) == target
        for entry in path_value.split(os.pathsep)
        if entry.strip().strip('"')
    )


def _has_cargo_binary(bin_dir: Path) -> bool:
    return any((bin_dir / name).is_file() for name in ("cargo.exe", "cargo"))


class RustCheck(BaseCheck):
    id = "rust"
    name = "Rust Toolchain"
    category = "toolchain"
    description = (
        "Check rustc/cargo availability, an MSVC rustup toolchain, ~/.cargo/bin on PATH, "
        "and the size of a shared Cargo target dir."
    )
    order = 33

    def _result(
        self,
        status: Status,
        summary: str,
        details: list[str] | None = None,
        fix_hint: str | None = None,
    ) -> CheckResult:
        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=status,
            summary=summary,
            details=details or [],
            fix_hint=fix_hint,
        )

    def run(self) -> CheckResult:
        bin_dir = cargo_bin_dir()
        bin_on_path = is_on_path(bin_dir, os.environ.get("PATH", ""))
        has_rustc = shutil.which("rustc") is not None
        has_cargo = shutil.which("cargo") is not None

        if not has_rustc and not has_cargo:
            if not bin_on_path and _has_cargo_binary(bin_dir):
                return self._result(
                    Status.WARN,
                    f"Rust is installed in {bin_dir} but that folder is not on PATH",
                    details=[f"Missing PATH entry: {bin_dir}"],
                    fix_hint=f"Add {bin_dir} to your user PATH and restart your terminal.",
                )
            return self._result(
                Status.INFO,
                "Rust is not installed or not on PATH (skipped)",
                fix_hint=_INSTALL_HINT,
            )

        if not (has_rustc and has_cargo):
            missing = "cargo" if has_rustc else "rustc"
            return self._result(
                Status.WARN,
                f"`{missing}` was not found on PATH (incomplete Rust toolchain)",
                fix_hint="Run `rustup show` to inspect the toolchain, or reinstall from https://rustup.rs/.",
            )

        rustc_version = _tool_version("rustc")
        cargo_version = _tool_version("cargo")
        if rustc_version is None or cargo_version is None:
            return self._result(
                Status.WARN,
                "rustc/cargo were found but their versions could not be read",
                fix_hint=(
                    "Run `rustc --version` and `cargo --version`; if rustup reports no default "
                    "toolchain, run `rustup default stable`."
                ),
            )

        details = [rustc_version, cargo_version, f"Cargo bin: {bin_dir}"]
        toolchain = _active_toolchain() if shutil.which("rustup") else None
        if toolchain:
            details.append(f"Active toolchain: {toolchain}")
        target_dir = shared_target_dir()
        target_size = None
        if target_dir is not None:
            if target_dir.is_dir():
                target_size = directory_size(target_dir)
                details.append(f"Shared target dir: {target_dir} ({format_bytes(target_size)})")
            else:
                details.append(f"Shared target dir: {target_dir} (not found)")
        if bin_dir.is_dir() and not bin_on_path:
            return self._result(
                Status.WARN,
                f"{bin_dir} is not on PATH; binaries from `cargo install` will not be found",
                details=details + [f"Missing PATH entry: {bin_dir}"],
                fix_hint=f"Add {bin_dir} to your user PATH and restart your terminal.",
            )

        if toolchain and _WINDOWS_GNU.search(toolchain):
            msvc_toolchain = _WINDOWS_GNU.sub("-pc-windows-msvc", toolchain)
            return self._result(
                Status.WARN,
                f"Active Rust toolchain `{toolchain}` is not MSVC, the recommended Windows toolchain",
                details=details,
                fix_hint=(
                    f"Run `rustup default {msvc_toolchain}` (needs Visual Studio C++ Build Tools; "
                    "see `wdd check --only msvc`)."
                ),
            )

        if target_size is not None and target_size >= _TARGET_DIR_WARN_BYTES:
            return self._result(
                Status.WARN,
                f"Shared Cargo target dir {target_dir} uses {format_bytes(target_size)}",
                details=details,
                fix_hint=(
                    "Run `cargo clean` in a project that builds into it; this deletes the whole shared "
                    "target dir and the next build recompiles from scratch."
                ),
            )

        return self._result(Status.OK, f"{rustc_version}; {cargo_version}", details=details)
