"""Check that Node.js Corepack is on PATH and report its version."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _corepack_version(executable: str) -> str | None:
    """Return Corepack's version string, or None when it cannot be read."""
    try:
        proc = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    output = (proc.stdout or proc.stderr).strip()
    return output.splitlines()[0] if output else None


class CorepackCheck(BaseCheck):
    id = "corepack"
    name = "Corepack"
    category = "toolchain"
    description = "Check whether Node.js Corepack is on PATH and report its version."
    order = 37

    def run(self) -> CheckResult:
        # On Windows corepack is a corepack.cmd shim, which subprocess can only
        # start by the full path that shutil.which resolves.
        executable = shutil.which("corepack")
        if not executable:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Corepack is not installed or not on PATH (skipped)",
                fix_hint=(
                    "Corepack ships with Node.js up to v24; on newer Node.js "
                    "install it with `npm install -g corepack`."
                ),
            )

        version = _corepack_version(executable)
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary="Corepack is on PATH but `corepack --version` could not be read",
                fix_hint="Run `corepack --version` in a terminal to see the error, or reinstall Corepack.",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"Corepack is installed ({version})",
        )
