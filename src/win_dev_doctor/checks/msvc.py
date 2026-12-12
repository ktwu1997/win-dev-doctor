"""Detect Visual Studio C++ Build Tools and the active compiler environment."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _find_vswhere() -> str | None:
    executable = shutil.which("vswhere.exe")
    if executable:
        return executable
    root = os.environ.get("PROGRAMFILES(X86)") or os.environ.get("PROGRAMFILES")
    if not root:
        return None
    return shutil.which(str(Path(root) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"))


class MsvcCheck(BaseCheck):
    id = "msvc"
    name = "Visual Studio C++ Build Tools"
    category = "toolchain"
    description = "Check for the MSVC compiler, its matching linker, and Visual Studio C++ installations."
    order = 95

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        compiler = shutil.which("cl.exe")
        linker = shutil.which("link.exe")
        if compiler and linker and Path(compiler).parent == Path(linker).parent:
            return CheckResult(
                self.id, self.name, self.category, Status.OK, "MSVC compiler and linker are on PATH"
            )

        vswhere = _find_vswhere()
        install = None
        if vswhere:
            install = _probe_tool(
                vswhere,
                [
                    vswhere,
                    "-latest",
                    "-products",
                    "*",
                    "-requiresAny",
                    "-requires",
                    "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                    "Microsoft.VisualStudio.Component.VC.Tools.ARM64",
                    "-property",
                    "installationPath",
                ],
            )
        if compiler or install:
            status = Status.WARN if compiler else Status.INFO
            return CheckResult(
                self.id,
                self.name,
                self.category,
                status,
                "MSVC tools found, but the developer environment is incomplete",
                fix_hint="Open a Visual Studio Developer Command Prompt for the target architecture.",
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.INFO,
            "Visual Studio C++ Build Tools were not detected",
            fix_hint="Install the Desktop development with C++ workload if native builds require MSVC.",
        )
