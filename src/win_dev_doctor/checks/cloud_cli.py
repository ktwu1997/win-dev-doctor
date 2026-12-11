"""Report installed cloud CLI versions without contacting cloud services."""

from __future__ import annotations

import shutil

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status

TOOLS = ("aws", "az", "gcloud")


class CloudCliCheck(BaseCheck):
    id = "cloud-cli"
    name = "Cloud CLIs"
    category = "toolchain"
    description = "Check which of aws, az and gcloud are on PATH and report their versions."
    order = 84

    def run(self) -> CheckResult:
        versions = []
        unreadable = []
        for name in TOOLS:
            executable = shutil.which(name)
            if not executable:
                continue
            version = _probe_tool(name, [executable, "--version"])
            if version:
                versions.append(version)
            else:
                unreadable.append(name)

        if unreadable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"Could not read the version of {', '.join(unreadable)}",
                versions,
            )
        if versions:
            return CheckResult(
                self.id, self.name, self.category, Status.OK, "Cloud CLI tools detected", versions
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.INFO,
            "None of aws, az or gcloud is on PATH (skipped)",
        )
