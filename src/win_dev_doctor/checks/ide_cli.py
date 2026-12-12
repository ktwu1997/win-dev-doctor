"""Check PATH for common editor launchers."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_EDITORS = (
    ("code", "Visual Studio Code", "Microsoft VS Code", "Code.exe"),
    ("cursor", "Cursor", "Cursor", "Cursor.exe"),
    ("windsurf", "Windsurf", "Windsurf", "Windsurf.exe"),
    ("zed", "Zed", "Zed", "zed.exe"),
    ("antigravity", "Antigravity", "Antigravity", "Antigravity.exe"),
)


def _windows_install_roots() -> set[Path]:
    roots = {Path(path) for name in ("PROGRAMFILES", "PROGRAMFILES(X86)") if (path := os.environ.get(name))}
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.add(Path(local) / "Programs")
    return {root for root in roots if root.is_absolute()}


class IdeCliCheck(BaseCheck):
    id = "ide-cli"
    name = "Editor CLI launchers"
    category = "toolchain"
    description = "Check editor launchers on PATH and common Windows installations missing a launcher."
    order = 90

    def run(self) -> CheckResult:
        roots = _windows_install_roots() if sys.platform == "win32" else ()
        details = []
        missing = []
        for command, name, directory, executable in _EDITORS:
            if shutil.which(command):
                details.append(f"{command}: on PATH")
            elif any((root / directory / executable).is_file() for root in roots):
                missing.append(command)
                details.append(f"{name}: installed, but {command} is missing from PATH")

        if missing:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"Editor launchers missing from PATH: {', '.join(missing)}",
                details,
                fix_hint="Enable the editor's CLI during setup or add its launcher directory to PATH.",
            )
        if not details:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "No supported editor launchers found on PATH"
            )
        return CheckResult(
            self.id, self.name, self.category, Status.OK, "Editor launchers available", details
        )
