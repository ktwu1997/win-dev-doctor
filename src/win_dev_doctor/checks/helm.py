"""Check that Helm is available on PATH and report its version."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


class HelmCheck(BaseCheck):
    id = "helm"
    name = "Helm"
    category = "toolchain"
    description = "Check whether Helm is on PATH and report its version."
    order = 52

    def run(self) -> CheckResult:
        executable = shutil.which("helm")
        if not executable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Helm is not installed or not on PATH (skipped)",
                fix_hint="Install the Helm CLI and add its executable to PATH.",
            )

        try:
            result = subprocess.run(
                [executable, "version", "--short"],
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
                    f"Helm is installed ({lines[0]})",
                )
        except (OSError, subprocess.SubprocessError):
            pass

        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN,
            "Helm is on PATH but its version output could not be read",
            fix_hint="Run `helm version --short` in a terminal to see the error.",
        )
