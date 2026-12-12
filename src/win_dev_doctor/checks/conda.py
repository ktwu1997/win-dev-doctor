"""Detect Conda-family tools and active interpreter shadowing."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status


class CondaCheck(BaseCheck):
    id = "conda"
    name = "Conda environment"
    category = "toolchain"
    description = (
        "Detect Conda-family tools and warn when an active environment may override a project interpreter."
    )
    order = 92

    def run(self) -> CheckResult:
        tools = [command for command in ("conda", "mamba", "micromamba") if shutil.which(command)]
        prefix = os.environ.get("CONDA_PREFIX")
        if not tools and not prefix:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "No Conda tools or active environment found"
            )

        details = [f"{command}: on PATH" for command in tools]
        if not prefix:
            return CheckResult(
                self.id, self.name, self.category, Status.OK, "Conda-family tools available", details
            )

        warnings = []
        if os.environ.get("CONDA_DEFAULT_ENV") == "base":
            warnings.append("The Conda base environment is active")
        python = shutil.which("python")
        venv_python = Path(".venv") / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        # Keep the launcher path: venv Python may itself be a symlink into Conda.
        if (
            python
            and venv_python.is_file()
            and Path(os.path.abspath(python)).is_relative_to(os.path.abspath(prefix))
        ):
            warnings.append("PATH resolves Python from Conda while this project has a .venv interpreter")
        if warnings:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "An active Conda environment may override tool selection",
                warnings + details,
                fix_hint="Deactivate Conda before using your project's .venv when appropriate.",
            )
        return CheckResult(self.id, self.name, self.category, Status.OK, "Conda environment active", details)
