"""Check that Starship is available on PATH and report its version."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


class StarshipCheck(BaseCheck):
    id = "starship"
    name = "Starship"
    category = "toolchain"
    description = "Check whether Starship is on PATH and report its version."
    order = 52

    def run(self) -> CheckResult:
        executable = shutil.which("starship")
        if not executable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Starship is not installed or not on PATH (skipped)",
                fix_hint="Install Starship and add the starship executable to PATH.",
            )

        try:
            result = subprocess.run(
                [executable, "--version"],
                capture_output=True,
                text=True,
                errors="replace",
                timeout=3,
                check=False,
            )
            lines = (result.stdout.strip() or result.stderr.strip()).splitlines()
            if result.returncode == 0 and lines:
                return CheckResult(
                    self.id,
                    self.name,
                    self.category,
                    Status.OK,
                    f"Starship is installed ({lines[0]})",
                )
        except (OSError, subprocess.SubprocessError):
            pass

        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN,
            "Starship is on PATH but its version output could not be read",
            fix_hint="Run `starship --version` in a terminal to see the error.",
        )
