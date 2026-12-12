"""Report CMake and common C++ build tools available to developers."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status

_TOOLS = ("cmake", "ninja", "clang", "ccache", "sccache")


def _visual_studio_has_cpp_tools() -> bool:
    if sys.platform != "win32":
        return False
    program_files = os.environ.get("PROGRAMFILES(X86)") or os.environ.get("PROGRAMFILES")
    if not program_files:
        return False
    vswhere = shutil.which(str(Path(program_files) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"))
    if not vswhere:
        return False
    return bool(
        _probe_tool(
            vswhere,
            [
                vswhere,
                "-latest",
                "-products",
                "*",
                "-requires",
                "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                "-property",
                "installationPath",
            ],
        )
    )


class CppToolsCheck(BaseCheck):
    id = "cpp-tools"
    name = "C++ build tools"
    category = "toolchain"
    description = "Report CMake, Ninja, Clang, and compiler cache tools and check for a CMake build backend."
    order = 89

    def run(self) -> CheckResult:
        paths = {tool: path for tool in _TOOLS if (path := shutil.which(tool))}
        if not paths:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "No C++ build tools found on PATH"
            )

        details = []
        missing_versions = []
        for tool, path in paths.items():
            version = _probe_tool(tool, [path, "--version"])
            if version:
                details.append(f"{tool}: {version}")
            else:
                details.append(f"{tool}: present, version unavailable")
                missing_versions.append(tool)

        if "cmake" in paths and not (
            "ninja" in paths
            or any(shutil.which(tool) for tool in ("make", "mingw32-make", "nmake", "msbuild"))
            or _visual_studio_has_cpp_tools()
        ):
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "CMake is on PATH, but no common build backend was detected",
                details,
                fix_hint="Install Ninja or use the developer environment for your project's CMake generator.",
            )
        if missing_versions:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"Could not read the version of {', '.join(missing_versions)}",
                details,
            )
        return CheckResult(self.id, self.name, self.category, Status.OK, "C++ build tools detected", details)
