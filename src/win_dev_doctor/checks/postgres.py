"""Check the PostgreSQL command-line client without connecting to a database."""

from __future__ import annotations

import shutil

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class PostgresCheck(BaseCheck):
    id = "postgres"
    name = "PostgreSQL client"
    category = "toolchain"
    description = "Check whether psql is on PATH and report the installed client version."
    order = 83

    def run(self) -> CheckResult:
        executable = shutil.which("psql")
        if not executable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "psql is not installed or not on PATH (skipped)",
                fix_hint="Install the PostgreSQL client tools and add their bin directory to PATH.",
            )
        version = _probe_tool("psql", [executable, "--version"])
        if not version:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "psql is on PATH but its client version could not be read",
                fix_hint="Run psql --version in this terminal to see the error.",
            )
        return CheckResult(self.id, self.name, self.category, Status.OK, version)
