"""Check Windows Subsystem for Linux (WSL) installation and distros."""

from __future__ import annotations

import shutil
import subprocess
import sys

from win_dev_doctor.command_output import decode_command_output
from win_dev_doctor.models import BaseCheck, CheckResult, Status


def list_wsl_distros() -> list[str] | None:
    """Return installed WSL distro names, or None if WSL is not installed."""
    wsl_bin = shutil.which("wsl.exe") or shutil.which("wsl")
    if not wsl_bin:
        return None
    try:
        proc = subprocess.run(
            [wsl_bin, "--list", "--quiet"],
            capture_output=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0:
            return []
        text = decode_command_output(proc.stdout)
        return [line.strip() for line in text.splitlines() if line.strip()]
    except (OSError, subprocess.SubprocessError):
        return []


class WslCheck(BaseCheck):
    id = "wsl"
    name = "WSL2 Status"
    category = "windows"
    description = "Check whether WSL is available and list installed Linux distributions."
    order = 50

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Skipped (Windows-only)",
            )

        distros = list_wsl_distros()
        if distros is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="WSL not installed",
                fix_hint="Install with `wsl --install` if you need Linux tooling.",
            )
        if not distros:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="WSL present, but no Linux distros installed",
                fix_hint="Run `wsl --install -d Ubuntu` to add a distro.",
            )
        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"WSL ready with {len(distros)} distro(s): {', '.join(distros[:4])}",
            details=distros,
        )
