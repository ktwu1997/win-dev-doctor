"""Check whether Homebrew's configured executable directory is on PATH."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class HomebrewCheck(BaseCheck):
    id = "homebrew"
    name = "Homebrew"
    category = "toolchain"
    description = "Check the installed Homebrew prefix and its bin directory on PATH."
    order = 96

    def run(self) -> CheckResult:
        if sys.platform not in ("darwin", "linux"):
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Skipped (macOS or Linux only)"
            )

        executable = shutil.which("brew")
        if not executable:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Homebrew is not on PATH (skipped)"
            )

        prefix = _probe_tool("brew", [executable, "--prefix"])
        if not prefix or not Path(prefix).is_absolute():
            return CheckResult(
                self.id, self.name, self.category, Status.WARN, "Homebrew could not report its prefix"
            )

        bin_directory = Path(prefix) / "bin"
        entries = {
            Path(os.path.normpath(entry)) for entry in os.environ.get("PATH", "").split(os.pathsep) if entry
        }
        if bin_directory not in entries:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "Homebrew's bin directory is missing from PATH",
                fix_hint="Use `brew shellenv` to see the environment setup for the installed prefix.",
            )
        return CheckResult(
            self.id, self.name, self.category, Status.OK, "Homebrew's bin directory is on PATH"
        )
