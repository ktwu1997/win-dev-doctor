"""Report the selected .NET SDK and local SDK and NuGet configuration."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_SDK_LINE = re.compile(r"\d+\.\d+\.\d+\S*\s+\[.+\]")


def _dotnet_output(executable: str, *args: str) -> str | None:
    try:
        completed = subprocess.run(
            [executable, *args],
            capture_output=True,
            text=True,
            timeout=3,
            check=True,
            env={**os.environ, "DOTNET_NOLOGO": "1", "DOTNET_CLI_TELEMETRY_OPTOUT": "1"},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.strip()


class DotnetCheck(BaseCheck):
    id = "dotnet"
    name = ".NET SDK"
    category = "toolchain"
    description = "Report the selected .NET SDK, installed SDK count, and local NuGet configuration."
    order = 39

    def _result(self, status: Status, summary: str, details: list[str] | None = None) -> CheckResult:
        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=status,
            summary=summary,
            details=details or [],
        )

    def run(self) -> CheckResult:
        executable = shutil.which("dotnet")
        if not executable:
            return self._result(Status.INFO, "dotnet was not found on PATH")

        version = _dotnet_output(executable, "--version")
        installed = _dotnet_output(executable, "--list-sdks")
        details = []
        status = Status.OK

        root = os.environ.get("DOTNET_ROOT")
        if root and (not Path(root).is_absolute() or not Path(root).is_dir()):
            details.append("DOTNET_ROOT does not point to an existing absolute directory")
            status = Status.WARN

        if installed == "" and not version:
            return self._result(
                Status.WARN if details else Status.INFO,
                "dotnet was found, but no .NET SDKs are installed",
                details,
            )
        sdk_count = sum(bool(_SDK_LINE.fullmatch(line.strip())) for line in (installed or "").splitlines())
        if sdk_count:
            details.append(f"Installed SDKs: {sdk_count}")
        else:
            details.append("Could not read the installed SDK inventory")
            status = Status.WARN

        if not version:
            return self._result(
                Status.WARN, "dotnet was found, but the .NET SDK version could not be read", details
            )

        major = version.partition(".")[0]
        if major.isdecimal() and int(major) >= 6:
            if _dotnet_output(executable, "nuget", "list", "source", "--format", "Short") is None:
                details.append("Could not read the NuGet source configuration")
                status = Status.WARN
            else:
                details.append("NuGet source configuration is readable")

        return self._result(status, f".NET SDK {version}", details)
