"""Check the developer directory selected by xcode-select on macOS."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class XcodeCltCheck(BaseCheck):
    id = "xcode-clt"
    name = "Xcode command-line tools"
    category = "toolchain"
    description = "Check that macOS has an existing developer directory selected by xcode-select."
    order = 97

    def run(self) -> CheckResult:
        if sys.platform != "darwin":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (macOS-only)")

        executable = shutil.which("xcode-select")
        if not executable:
            return CheckResult(self.id, self.name, self.category, Status.WARN, "xcode-select is not on PATH")

        developer_directory = _probe_tool("xcode-select", [executable, "-p"])
        if (
            developer_directory
            and Path(developer_directory).is_absolute()
            and Path(developer_directory).is_dir()
        ):
            return CheckResult(
                self.id, self.name, self.category, Status.OK, "Xcode developer directory is configured"
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN,
            "No existing Xcode developer directory is selected",
            fix_hint="Check `xcode-select -p`, or install tools with `xcode-select --install`.",
        )
