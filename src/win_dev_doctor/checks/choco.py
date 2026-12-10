"""Check that the Chocolatey package manager (choco) is on PATH."""

from __future__ import annotations

import shutil
import subprocess
import sys

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _choco_version(path: str) -> str | None:
    try:
        proc = subprocess.run(
            [path, "--version"],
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
    return output.splitlines()[0].strip() if output else None


class ChocoCheck(BaseCheck):
    id = "choco"
    name = "Chocolatey"
    category = "toolchain"
    description = "Check whether the Chocolatey package manager (choco) is on PATH and report its version."
    order = 68

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Skipped (Windows-only)",
            )

        path = shutil.which("choco")
        if not path:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="choco is not installed or not on PATH (skipped)",
                fix_hint=(
                    "Install Chocolatey from https://chocolatey.org/install if you manage packages with it."
                ),
            )

        version = _choco_version(path)
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary="Found choco but its version could not be read",
                fix_hint="Run `choco --version` in a terminal to see the error, or reinstall Chocolatey.",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"Chocolatey installed ({version})",
        )
