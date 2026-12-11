"""Inspect the Ruby toolchain visible on PATH."""

from __future__ import annotations

import shutil

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class RubyEnvCheck(BaseCheck):
    id = "ruby-env"
    name = "Ruby toolchain"
    category = "toolchain"
    description = "Report the Ruby, RubyGems, and Bundler versions on PATH."
    order = 84

    def run(self) -> CheckResult:
        ruby = shutil.which("ruby")
        if not ruby:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Ruby is not on PATH (skipped)"
            )

        details = []
        failed = []
        for name, executable in (
            ("ruby", ruby),
            ("gem", shutil.which("gem")),
            ("bundle", shutil.which("bundle")),
        ):
            if not executable:
                details.append(f"{name}: not on PATH")
                continue
            version = _probe_tool(name, [executable, "--version"])
            if version:
                details.append(f"{name}: {version}")
            else:
                failed.append(name)

        summary = (
            f"Could not read the version of {', '.join(failed)}" if failed else "Ruby toolchain detected"
        )
        return CheckResult(
            self.id, self.name, self.category, Status.WARN if failed else Status.OK, summary, details
        )
