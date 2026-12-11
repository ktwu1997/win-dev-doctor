"""Check for the Taskfile runner without mistaking Taskwarrior for it."""

from __future__ import annotations

import shutil

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class TaskRunnerCheck(BaseCheck):
    id = "task-runner"
    name = "Task (Taskfile)"
    category = "toolchain"
    description = "Check whether the Taskfile runner is on PATH and report its version."
    order = 52

    def run(self) -> CheckResult:
        executable = shutil.which("task")
        if not executable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "The Taskfile runner is not on PATH (skipped)",
            )
        version = _probe_tool("task", [executable, "--version"])
        if version is None:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "Could not read the output of task --version",
            )
        if not version.casefold().startswith("task version:"):
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "The task executable on PATH is not the Taskfile runner",
            )
        return CheckResult(self.id, self.name, self.category, Status.OK, version)
