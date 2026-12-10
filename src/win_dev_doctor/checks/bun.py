"""Check the Bun runtime and whether Bun's bin directory is on PATH."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from win_dev_doctor.checks.rust import is_on_path
from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _bun_version(executable: str) -> str | None:
    """Return Bun's version string, or None when it cannot be read."""
    try:
        proc = subprocess.run(
            [executable, "--version"],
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


def bun_bin_dir() -> Path:
    """Return the Bun bin directory, honoring BUN_INSTALL (default: ~/.bun/bin)."""
    bun_install = os.environ.get("BUN_INSTALL", "").strip()
    root = Path(bun_install).expanduser() if bun_install else Path.home() / ".bun"
    return root / "bin"


def _has_bun_binary(bin_dir: Path) -> bool:
    return any((bin_dir / name).is_file() for name in ("bun.exe", "bun"))


class BunCheck(BaseCheck):
    id = "bun"
    name = "Bun"
    category = "toolchain"
    description = "Check whether the Bun runtime is installed and ~/.bun/bin is on PATH."
    order = 36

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
        bin_dir = bun_bin_dir()
        bin_on_path = is_on_path(bin_dir, os.environ.get("PATH", ""))
        path_hint = f"Add {bin_dir} to your user PATH and restart your terminal."
        # shutil.which resolves the full path so a bun.cmd shim (npm) can start.
        executable = shutil.which("bun")

        if not executable:
            if not bin_on_path and _has_bun_binary(bin_dir):
                return self._result(
                    Status.WARN,
                    f"Bun is installed in {bin_dir} but that folder is not on PATH",
                    details=[f"Missing PATH entry: {bin_dir}"],
                    fix_hint=path_hint,
                )
            return self._result(
                Status.INFO,
                "Bun is not installed or not on PATH (skipped)",
                fix_hint='Install Bun with `powershell -c "irm bun.sh/install.ps1 | iex"` if you need it.',
            )

        version = _bun_version(executable)
        if version is None:
            return self._result(
                Status.WARN,
                "Bun is on PATH but `bun --version` could not be read",
                fix_hint="Run `bun --version` in a terminal to see the error, or reinstall Bun.",
            )

        details = [f"bun {version}", f"Bun bin: {bin_dir}"]
        if bin_dir.is_dir() and not bin_on_path:
            return self._result(
                Status.WARN,
                f"{bin_dir} is not on PATH; binaries from `bun add -g` will not be found",
                details=details + [f"Missing PATH entry: {bin_dir}"],
                fix_hint=path_hint,
            )

        return self._result(Status.OK, f"Bun {version}", details=details)
