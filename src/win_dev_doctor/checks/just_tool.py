"""Check that the just command runner is on PATH and report its version."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _just_version(executable: str) -> str | None:
    """Return just's version string, or None when it cannot be read."""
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


class JustCheck(BaseCheck):
    id = "just"
    name = "just"
    category = "toolchain"
    description = "Check whether the just command runner is on PATH and report its version."
    order = 43

    def run(self) -> CheckResult:
        # npm installs just as a just.cmd shim, which subprocess can only start
        # by the full path that shutil.which resolves.
        executable = shutil.which("just")
        if not executable:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="just is not installed or not on PATH (skipped)",
                fix_hint="Install just with `winget install Casey.Just` and ensure it is on PATH.",
            )

        version = _just_version(executable)
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary="just is on PATH but `just --version` could not be read",
                fix_hint="Run `just --version` in a terminal to see the error, or reinstall just.",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"just is installed ({version})",
        )
