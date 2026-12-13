"""Check whether the Docker CLI can reach its configured engine."""

from __future__ import annotations

import shutil

from win_dev_doctor.checks.dev_tools import (
    PROBE_REASON_TIMEOUT,
    TOOL_PROBE_TIMEOUT_SECONDS,
    probe_tool_bounded,
)
from win_dev_doctor.models import BaseCheck, CheckResult, Status

_DOCKER_ENGINE_TIMEOUT = TOOL_PROBE_TIMEOUT_SECONDS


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

        probe = probe_tool_bounded(
            "docker",
            [executable, "version", "--format", "{{.Server.Version}}"],
            timeout=_DOCKER_ENGINE_TIMEOUT,
        )
        if probe.reason == PROBE_REASON_TIMEOUT:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"Docker engine did not answer within {_DOCKER_ENGINE_TIMEOUT:.0f}s",
                fix_hint=(
                    "Docker Desktop is probably stopped: start it, wait for the whale icon, "
                    "then run `docker version`."
                ),
            )
        if not probe.version or probe.version == "<no value>":
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "Docker CLI found, but its engine did not respond",
                fix_hint="Use `docker version` to check the active context and start its engine if needed.",
            )
        return CheckResult(
            self.id, self.name, self.category, Status.OK, f"Docker engine is reachable ({probe.version})"
        )
