"""Inspect WinGet availability and local source configuration."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.command_output import decode_command_output
from win_dev_doctor.models import BaseCheck, CheckResult, Status

_CORE_PACKAGES = re.compile(
    r"(?:Git\.Git|astral-sh\.uv|OpenJS\.NodeJS(?:\.LTS)?|Python\.Python(?:\.\d+\.\d+)?)",
    re.IGNORECASE,
)


def _available_developer_upgrades(executable: str) -> list[str] | None:
    try:
        result = subprocess.run(
            [executable, "upgrade", "--disable-interactivity"],
            capture_output=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    updates: dict[str, str] = {}
    for line in decode_command_output(result.stdout).splitlines():
        fields = re.split(r"\s{2,}", line.strip())
        if len(fields) >= 4 and _CORE_PACKAGES.fullmatch(fields[1]):
            updates[fields[1].casefold()] = f"{fields[1]}: {fields[2]} → {fields[3]}"
    return list(updates.values())


class WinGetCheck(BaseCheck):
    id = "winget"
    name = "WinGet"
    category = "toolchain"
    description = "Report WinGet health and available upgrades for common developer packages."
    order = 86

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        executable = shutil.which("winget")
        if not executable:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "WinGet is not on PATH (skipped)"
            )

        version = _probe_tool("winget", [executable, "--version"])
        if not version:
            return CheckResult(
                self.id, self.name, self.category, Status.WARN, "Could not read the WinGet version"
            )

        sources = _probe_tool("winget", [executable, "source", "list", "--disable-interactivity"])
        if not sources:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"WinGet {version} could not list configured sources",
                fix_hint="Run `winget source list` in a terminal to inspect the error.",
            )
        upgrades = _available_developer_upgrades(executable)
        if upgrades is None:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                f"WinGet {version} can list sources; upgrade availability could not be read",
            )
        if upgrades:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"WinGet {version} found {len(upgrades)} developer package update(s)",
                details=upgrades,
                fix_hint="Run `winget upgrade` to review the available updates.",
            )
        return CheckResult(
            self.id, self.name, self.category, Status.OK, f"WinGet {version} found no developer updates"
        )
