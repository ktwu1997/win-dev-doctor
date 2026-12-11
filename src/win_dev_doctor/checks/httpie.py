"""Check that HTTPie is available on PATH and report its version."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


class HttpieCheck(BaseCheck):
    id = "httpie"
    name = "HTTPie"
    category = "toolchain"
    description = "Check whether HTTPie is on PATH and report its version."
    order = 52

    def run(self) -> CheckResult:
        executable = shutil.which("http")
        if not executable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "HTTPie is not installed or not on PATH (skipped)",
                fix_hint="Install the HTTPie CLI and make sure its http executable is on PATH.",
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
                    f"HTTPie is installed ({lines[0]})",
                )
        except (OSError, subprocess.SubprocessError):
            pass

        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN,
            "HTTPie is on PATH but its version output could not be read",
            fix_hint="Run `http --version` in a terminal to see the error.",
        )
