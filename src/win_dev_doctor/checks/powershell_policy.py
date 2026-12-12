"""Report the effective Windows PowerShell policy and current user's profile size."""

from __future__ import annotations

import shutil
import stat
import subprocess
import sys
from pathlib import Path

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.command_output import decode_command_output
from win_dev_doctor.models import BaseCheck, CheckResult, Status

_PROFILE_WARN_BYTES = 64 * 1024
POLICIES = {
    "remotesigned": "RemoteSigned",
    "restricted": "Restricted",
    "unrestricted": "Unrestricted",
    "bypass": "Bypass",
    "undefined": "Undefined",
    "allsigned": "AllSigned",
    "default": "Default",
}


def _profile_details(executable: str) -> tuple[str, bool]:
    try:
        result = subprocess.run(
            [
                executable,
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $PROFILE.CurrentUserCurrentHost",
            ],
            capture_output=True,
            timeout=3,
            check=False,
        )
        output = decode_command_output(result.stdout).strip()
        if result.returncode != 0 or not output or not Path(output).is_absolute():
            return "Current-user PowerShell profile path unavailable", False
        metadata = Path(output).stat()
    except FileNotFoundError:
        return "No current-user profile script", False
    except (OSError, ValueError, subprocess.SubprocessError):
        return "Could not inspect the current-user PowerShell profile", False
    if not stat.S_ISREG(metadata.st_mode):
        return "Current-user PowerShell profile is not a regular file", False
    large = metadata.st_size > _PROFILE_WARN_BYTES
    size = f"{metadata.st_size / 1024:.1f} KiB"
    if large:
        return f"Current-user profile is large ({size}; review threshold: 64 KiB)", True
    return f"Current-user profile: {size}", False


class PowerShellPolicyCheck(BaseCheck):
    id = "powershell-policy"
    name = "PowerShell execution policy"
    category = "windows"
    description = "Inspect the effective Windows PowerShell execution policy and user profile size."
    order = 24

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        for binary in ("powershell.exe", "pwsh.exe"):
            executable = shutil.which(binary)
            if executable:
                break
        else:
            return CheckResult(self.id, self.name, self.category, Status.INFO, "PowerShell is not on PATH")

        output = _probe_tool(
            binary, [executable, "-NoProfile", "-NonInteractive", "-Command", "Get-ExecutionPolicy"]
        )
        detail, large = _profile_details(executable)
        policy = POLICIES.get(output.casefold()) if output else None
        if policy is None or policy in {"Default", "Undefined"}:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN if large else Status.INFO,
                "Could not determine the effective execution policy",
                details=[detail],
                fix_hint="Run Get-ExecutionPolicy in the PowerShell session you use for development.",
            )
        if policy == "Restricted":
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "PowerShell execution policy is Restricted, which blocks local .ps1 scripts",
                details=[detail],
                fix_hint="Check Get-ExecutionPolicy -List and follow this PC's approved procedure.",
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN if large else Status.OK,
            f"PowerShell execution policy is {policy}",
            details=[detail],
            fix_hint="Review the profile for code that can be loaded on demand." if large else "",
        )
