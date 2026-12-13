"""Check the Podman CLI and whether a Podman machine is running."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _podman_version(executable: str) -> str | None:
    try:
        proc = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    output = (proc.stdout or proc.stderr).strip()
    return output.splitlines()[0] if output else None


def _podman_machines(executable: str) -> list[dict] | str:
    """Return the machines from `podman machine list`, or why they could not be read."""
    try:
        proc = subprocess.run(
            [executable, "machine", "list", "--format", "json"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "`podman machine list` timed out"
    except (OSError, subprocess.SubprocessError):
        return "`podman machine list` could not be run"
    if proc.returncode != 0:
        return "`podman machine list` failed"
    try:
        machines = json.loads(proc.stdout)
    except ValueError:
        machines = None
    if not isinstance(machines, list):
        return "`podman machine list` returned invalid JSON"
    return [machine for machine in machines if isinstance(machine, dict)]


class PodmanCheck(BaseCheck):
    id = "podman"
    name = "Podman"
    category = "toolchain"
    description = "Check whether Podman is on PATH and its Podman machine is running."
    order = 92

    def run(self) -> CheckResult:
        executable = shutil.which("podman")
        if not executable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "podman is not installed or not on PATH (skipped)",
                fix_hint="Install Podman (or Podman Desktop) and ensure podman is on PATH.",
            )

        version = _podman_version(executable)
        if version is None:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "podman is on PATH but `podman --version` could not be read",
                fix_hint="Run `podman --version` in a terminal to see the error, or reinstall Podman.",
            )

        if sys.platform.startswith("linux"):
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.OK,
                f"podman is installed ({version}; runs natively on Linux)",
            )

        machines = _podman_machines(executable)
        if isinstance(machines, str):
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"podman is installed ({version}), but {machines}",
                fix_hint="Run `podman machine list` in a terminal to see the error.",
            )
        if not machines:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"podman is installed ({version}), but no Podman machine exists",
                fix_hint="Create and start one with `podman machine init` and `podman machine start`.",
            )

        details = [
            f"{machine.get('Name', '?')}: {'running' if machine.get('Running') is True else 'stopped'}"
            for machine in machines
        ]
        running = [machine for machine in machines if machine.get("Running") is True]
        if running:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.OK,
                f"podman is installed ({version}); machine '{running[0].get('Name', '?')}' is running",
                details=details,
            )

        default = next((machine for machine in machines if machine.get("Default") is True), machines[0])
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN,
            f"podman is installed ({version}), but machine '{default.get('Name', '?')}' is stopped",
            details=details,
            fix_hint="Start it with `podman machine start`.",
        )
