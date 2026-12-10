"""Check that Ruff (Python linter and formatter) is on PATH."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _ruff_version() -> str | None:
    try:
        proc = subprocess.run(
            ["ruff", "--version"],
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


class RuffCheck(BaseCheck):
    id = "ruff"
    name = "Ruff"
    category = "toolchain"
    description = "Check whether Ruff is on PATH and report its version."
    order = 65

    def run(self) -> CheckResult:
        if not shutil.which("ruff"):
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Ruff is not installed or not on PATH (skipped)",
                fix_hint=(
                    "Install Ruff with `uv tool install ruff` or `pipx install ruff` "
                    "if you lint or format Python from the terminal."
                ),
            )

        version = _ruff_version()
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary="Ruff is on PATH but `ruff --version` could not be read",
                fix_hint="Run `ruff --version` in a terminal to see the error, or reinstall Ruff.",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"Ruff is installed ({version})",
        )
