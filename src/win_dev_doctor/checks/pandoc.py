"""Check that pandoc (document converter) is on PATH."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _pandoc_version() -> str | None:
    try:
        proc = subprocess.run(
            ["pandoc", "--version"],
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


class PandocCheck(BaseCheck):
    id = "pandoc"
    name = "pandoc"
    category = "toolchain"
    description = "Check whether pandoc (document converter) is on PATH and report its version."
    order = 55

    def run(self) -> CheckResult:
        if not shutil.which("pandoc"):
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="pandoc is not installed or not on PATH (skipped)",
                fix_hint="Install pandoc with `winget install JohnMacFarlane.Pandoc`.",
            )

        version = _pandoc_version()
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary="pandoc is on PATH but `pandoc --version` could not be read",
                fix_hint="Run `pandoc --version` in a terminal to see the error, or reinstall pandoc.",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"pandoc is installed ({version})",
        )
