"""Check that Graphviz (`dot`) is on PATH."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _dot_version() -> str | None:
    try:
        proc = subprocess.run(
            ["dot", "-V"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    # `dot -V` prints its version to stderr.
    output = (proc.stderr or proc.stdout).strip()
    return output.splitlines()[0] if output else None


class GraphvizCheck(BaseCheck):
    id = "graphviz"
    name = "Graphviz"
    category = "toolchain"
    description = "Check whether Graphviz (`dot`) is on PATH and report its version."
    order = 55

    def run(self) -> CheckResult:
        if not shutil.which("dot"):
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Graphviz (dot) is not installed or not on PATH (skipped)",
                fix_hint=(
                    "Install Graphviz with `winget install Graphviz.Graphviz`. "
                    "If it is already installed, add `C:\\Program Files\\Graphviz\\bin` to PATH."
                ),
            )

        version = _dot_version()
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary="dot is on PATH but `dot -V` could not be read",
                fix_hint="Run `dot -V` in a terminal to see the error, or reinstall Graphviz.",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"Graphviz is installed ({version})",
        )
