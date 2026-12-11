"""Inspect WinGet availability and local source configuration."""

from __future__ import annotations

import shutil
import sys

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class WinGetCheck(BaseCheck):
    id = "winget"
    name = "WinGet"
    category = "toolchain"
    description = "Report the WinGet version and whether it can list configured sources."
    order = 86

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        executable = shutil.which("winget")
        if not executable:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "WinGet is not on PATH (skipped)"
            )

        version = _probe_tool("winget", [executable, "--version"])
        if not version:
            return CheckResult(
                self.id, self.name, self.category, Status.WARN, "Could not read the WinGet version"
            )

        sources = _probe_tool("winget", [executable, "source", "list", "--disable-interactivity"])
        if not sources:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"WinGet {version} could not list configured sources",
                fix_hint="Run `winget source list` in a terminal to inspect the error.",
            )
        return CheckResult(
            self.id, self.name, self.category, Status.OK, f"WinGet {version} can list its sources"
        )
