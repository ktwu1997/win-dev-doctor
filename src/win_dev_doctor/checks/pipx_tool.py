"""Check that pipx is on PATH."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _pipx_version() -> str | None:
    try:
        proc = subprocess.run(
            ["pipx", "--version"],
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


class PipxCheck(BaseCheck):
    id = "pipx"
    name = "pipx"
    category = "toolchain"
    description = "Report the pipx version and whether its installed apps can be found on PATH."
    order = 43

    def run(self) -> CheckResult:
        executable = shutil.which("pipx")
        if not executable:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="pipx is not installed or not on PATH (skipped)",
                fix_hint="Install pipx with `python -m pip install --user pipx`.",
            )

        version = _pipx_version()
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary="pipx is on PATH but `pipx --version` could not be read",
                fix_hint="Run `pipx --version` in a terminal to see the error, or reinstall pipx.",
            )

        bin_dir = _probe_tool("pipx", [executable, "environment", "--value", "PIPX_BIN_DIR"])
        if not bin_dir or not Path(bin_dir).is_absolute():
            details = ["Could not determine the pipx app directory"]
        else:
            path_entries = {
                os.path.normcase(os.path.normpath(entry.strip('"')))
                for entry in os.environ.get("PATH", "").split(os.pathsep)
                if entry
            }
            if os.path.normcase(os.path.normpath(bin_dir)) not in path_entries:
                return CheckResult(
                    self.id,
                    self.name,
                    self.category,
                    Status.WARN,
                    f"pipx is installed ({version}), but its app directory is missing from PATH",
                    fix_hint="Run `pipx ensurepath` and reopen the terminal to use apps installed by pipx.",
                )
            details = ["pipx app directory is on PATH"]

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"pipx is installed ({version})",
            details=details,
        )
