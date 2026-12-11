"""Report the effective Windows PowerShell execution policy."""

from __future__ import annotations

import shutil
import sys

from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status

POLICIES = {
    "remotesigned": "RemoteSigned",
    "restricted": "Restricted",
    "unrestricted": "Unrestricted",
    "bypass": "Bypass",
    "undefined": "Undefined",
    "allsigned": "AllSigned",
    "default": "Default",
}


class PowerShellPolicyCheck(BaseCheck):
    id = "powershell-policy"
    name = "PowerShell execution policy"
    category = "windows"
    description = "Inspect the effective PowerShell execution policy on Windows."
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
        policy = POLICIES.get(output.casefold()) if output else None
        if policy is None or policy in {"Default", "Undefined"}:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Could not determine the effective execution policy",
                fix_hint="Run Get-ExecutionPolicy in the PowerShell session you use for development.",
            )
        if policy == "Restricted":
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "PowerShell execution policy is Restricted, which blocks local .ps1 scripts",
                fix_hint="Check Get-ExecutionPolicy -List and follow this PC's approved procedure.",
            )
        return CheckResult(
            self.id, self.name, self.category, Status.OK, f"PowerShell execution policy is {policy}"
        )
