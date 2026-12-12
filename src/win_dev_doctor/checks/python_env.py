"""Report Python project environment activation and pip install defaults."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_TRUE_VALUES = {"1", "true", "yes", "on"}


class PythonEnvCheck(BaseCheck):
    id = "python-env"
    name = "Python project environment"
    category = "toolchain"
    description = "Check active Python environments, the project .venv, and pip install defaults."
    order = 101

    def run(self) -> CheckResult:
        active = os.environ.get("VIRTUAL_ENV") or os.environ.get("CONDA_PREFIX")
        workspace = Path.cwd()
        project = workspace / ".venv"
        pip = shutil.which("pip")
        uv = shutil.which("uv")
        details = []
        if active:
            details.append("VIRTUAL_ENV is set" if os.environ.get("VIRTUAL_ENV") else "CONDA_PREFIX is set")
        if uv:
            details.append("uv is on PATH")

        if project.is_dir() and (not active or Path(active).resolve() != project.resolve()):
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "The project .venv is not the active environment",
                details,
                fix_hint="Use the project's .venv interpreter or run the project command with uv.",
            )
        python_project = (workspace / "pyproject.toml").is_file() or (
            workspace / "requirements.txt"
        ).is_file()
        if python_project and not active and pip and not uv:
            restricted = any(
                os.environ.get(key, "").strip().lower() in _TRUE_VALUES
                for key in ("PIP_USER", "PIP_REQUIRE_VIRTUALENV")
            )
            if not restricted:
                return CheckResult(
                    self.id,
                    self.name,
                    self.category,
                    Status.WARN,
                    "pip is on PATH with no active environment or user-install override",
                    details,
                    fix_hint="Activate an environment or explicitly choose a user install when appropriate.",
                )
        if not active and not pip and not uv:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "No Python environment or package tools detected",
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.OK,
            "Python environment and install settings checked",
            details,
        )
