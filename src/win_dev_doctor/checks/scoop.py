"""Detect the Scoop package manager on PATH."""

from __future__ import annotations

import shutil

from win_dev_doctor.models import BaseCheck, CheckResult, Status


class ScoopCheck(BaseCheck):
    id = "scoop"
    name = "Scoop"
    category = "toolchain"
    description = "Check whether the Scoop package manager is on PATH."
    order = 85

    def run(self) -> CheckResult:
        if shutil.which("scoop"):
            return CheckResult(self.id, self.name, self.category, Status.OK, "Scoop is available on PATH")
        return CheckResult(self.id, self.name, self.category, Status.INFO, "Scoop is not on PATH (skipped)")
