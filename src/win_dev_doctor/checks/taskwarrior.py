"""Check that Taskwarrior is available on PATH."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _taskwarrior_version() -> str | None:
    """Return Taskwarrior's version string, or None when it cannot be read."""
    try:
        proc = subprocess.run(
            ["task", "--version"],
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


class TaskwarriorCheck(BaseCheck):
    id = "taskwarrior"
    name = "Taskwarrior"
    category = "toolchain"
    description = "Check whether Taskwarrior is on PATH and report its version."
    order = 49

    def run(self) -> CheckResult:
        if not shutil.which("task"):
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Taskwarrior is not installed or not on PATH (skipped)",
                fix_hint="Install Taskwarrior and ensure its `task` executable is on PATH.",
            )

        version = _taskwarrior_version()
        if version and version.casefold().startswith("task version:"):
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "The task executable on PATH is the Taskfile runner",
            )
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary="Taskwarrior is on PATH but `task --version` could not be read",
                fix_hint="Run `task --version` in a terminal to see the error, or reinstall Taskwarrior.",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"Taskwarrior is installed ({version})",
        )
