"""Inspect locally installed PHP and Composer tools."""

from __future__ import annotations

import shutil

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class PhpEnvCheck(BaseCheck):
    id = "php-env"
    name = "PHP and Composer"
    category = "toolchain"
    description = "Report the PHP CLI and optional Composer versions on PATH."
    order = 83

    def run(self) -> CheckResult:
        php = shutil.which("php")
        if not php:
            return CheckResult(self.id, self.name, self.category, Status.INFO, "PHP is not on PATH (skipped)")

        composer = shutil.which("composer")
        versions = []
        failed = []
        for name, executable in (("php", php), ("composer", composer)):
            if executable:
                version = _probe_tool(name, [executable, "--version"])
                if version:
                    versions.append(version)
                else:
                    failed.append(name)

        if not composer:
            versions.append("Composer is not on PATH")
        summary = f"Could not read the version of {', '.join(failed)}" if failed else "PHP toolchain detected"
        return CheckResult(
            self.id, self.name, self.category, Status.WARN if failed else Status.OK, summary, versions
        )
