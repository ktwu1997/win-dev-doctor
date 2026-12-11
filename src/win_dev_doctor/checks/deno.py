"""Check Deno's version and the PATH entry for globally installed commands."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _path_key(value: str) -> str:
    return os.path.normcase(os.path.abspath(os.path.expandvars(os.path.expanduser(value.strip().strip('"')))))


class DenoCheck(BaseCheck):
    id = "deno"
    name = "Deno"
    category = "toolchain"
    description = "Check the Deno runtime version and its global command directory on PATH."
    order = 83

    def run(self) -> CheckResult:
        deno = shutil.which("deno")
        if not deno:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Deno is not on PATH (skipped)"
            )

        version = _probe_tool("deno", [deno, "--version"])
        install_root = os.environ.get("DENO_INSTALL_ROOT")
        bin_dir = (Path(install_root).expanduser() if install_root else Path.home() / ".deno") / "bin"
        entries = os.environ.get("PATH", "").split(os.pathsep)
        on_path = any(_path_key(entry) == _path_key(str(bin_dir)) for entry in entries if entry.strip())
        details = [version] if version else ["Deno version could not be read"]
        details.append(f"{bin_dir} {'is' if on_path else 'is not'} on PATH")
        if not version or (bin_dir.is_dir() and not on_path):
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "Deno is installed with a toolchain issue",
                details,
                fix_hint="Check deno --version and add the global command directory to PATH if you use it.",
            )
        return CheckResult(self.id, self.name, self.category, Status.OK, "Deno is installed", details)
