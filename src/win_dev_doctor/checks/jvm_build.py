"""Check the local Maven and Gradle CLIs."""

from __future__ import annotations

import re
import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status

TOOLS = (("mvn", "Maven", "Apache Maven "), ("gradle", "Gradle", "Gradle "))
ANSI_COLOUR = re.compile(r"\x1b\[[\d;]*m")


def _version_line(executable: str, prefix: str) -> str | None:
    try:
        proc = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    output = ANSI_COLOUR.sub("", f"{proc.stdout}\n{proc.stderr}")
    return next((line.strip() for line in output.splitlines() if line.strip().startswith(prefix)), None)


class JvmBuildCheck(BaseCheck):
    id = "jvm-build"
    name = "JVM build tools"
    category = "toolchain"
    description = "Report the versions of Maven and Gradle found on PATH."
    order = 82

    def run(self) -> CheckResult:
        versions = []
        unreadable = []
        for binary, name, prefix in TOOLS:
            executable = shutil.which(binary)
            if executable is None:
                continue
            version = _version_line(executable, prefix)
            if version is None:
                unreadable.append(name)
            else:
                versions.append(version)
        if unreadable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"Could not read the version of {', '.join(unreadable)}",
                details=versions,
            )
        if versions:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.OK,
                ", ".join(versions),
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.INFO,
            "Neither Maven nor Gradle is on PATH (skipped)",
        )
