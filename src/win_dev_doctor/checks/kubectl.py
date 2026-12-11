"""Check that kubectl is available on PATH and report its version."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


class KubectlCheck(BaseCheck):
    id = "kubectl"
    name = "kubectl"
    category = "toolchain"
    description = "Check whether kubectl is on PATH and report its version."
    order = 52

    def run(self) -> CheckResult:
        executable = shutil.which("kubectl")
        if not executable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "kubectl is not installed or not on PATH (skipped)",
                fix_hint="Install kubectl and ensure its executable is on PATH.",
            )

        try:
            result = subprocess.run(
                [executable, "version", "--client"],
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
                    f"kubectl is installed ({lines[0]})",
                )
        except (OSError, subprocess.SubprocessError):
            pass

        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN,
            "kubectl is on PATH but its version output could not be read",
            fix_hint="Run `kubectl version --client` in a terminal to see the error.",
        )
