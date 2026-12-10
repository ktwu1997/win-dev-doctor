"""Check that lazygit is available on PATH."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _lazygit_version(executable: str) -> str | None:
    """Return lazygit's version, or None when it cannot be read."""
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
    if not output:
        return None
    first_line = output.splitlines()[0]
    # lazygit prints one line of comma-separated fields, such as
    # "commit=..., version=0.44.1, os=windows, arch=amd64, git version=2.47.0".
    for field in first_line.split(","):
        key, _, value = field.strip().partition("=")
        if key == "version" and value:
            return value
    return first_line


class LazygitCheck(BaseCheck):
    id = "lazygit"
    name = "lazygit"
    category = "toolchain"
    description = "Check whether lazygit is on PATH and report its version."
    order = 52

    def run(self) -> CheckResult:
        executable = shutil.which("lazygit")
        if not executable:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="lazygit is not installed or not on PATH (skipped)",
                fix_hint="Install lazygit and ensure the `lazygit` executable is on PATH.",
            )

        version = _lazygit_version(executable)
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary="lazygit is on PATH but `lazygit --version` could not be read",
                fix_hint="Run `lazygit --version` in a terminal to see the error, or reinstall lazygit.",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"lazygit is installed ({version})",
        )
