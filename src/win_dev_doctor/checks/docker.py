"""Check whether the Docker CLI can reach its configured engine."""

from __future__ import annotations

import shutil

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class DockerCheck(BaseCheck):
    id = "docker"
    name = "Docker engine"
    category = "toolchain"
    description = "Check whether Docker is on PATH and its configured engine responds."
    order = 91

    def run(self) -> CheckResult:
        executable = shutil.which("docker")
        if not executable:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Docker is not on PATH (skipped)"
            )

        version = _probe_tool("docker", [executable, "version", "--format", "{{.Server.Version}}"])
        if not version or version == "<no value>":
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "Docker CLI found, but its engine did not respond",
                fix_hint="Use `docker version` to check the active context and start its engine if needed.",
            )
        return CheckResult(
            self.id, self.name, self.category, Status.OK, f"Docker engine is reachable ({version})"
        )
