"""Check that Fast Node Manager is available on PATH and report its version."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


class FnmCheck(BaseCheck):
    id = "fnm"
    name = "Fast Node Manager"
    category = "toolchain"
    description = "Check whether Fast Node Manager is on PATH and report its version."
    order = 52

    def run(self) -> CheckResult:
        executable = shutil.which("fnm")
        if not executable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Fast Node Manager is not installed or not on PATH (skipped)",
                fix_hint="Install fnm and add it to PATH before using it to switch Node.js versions.",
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
                    f"Fast Node Manager is installed ({lines[0]})",
                )
        except (OSError, subprocess.SubprocessError):
            pass

        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN,
            "Fast Node Manager is on PATH but its version output could not be read",
            fix_hint="Run `fnm --version` in a terminal to see the error.",
        )
