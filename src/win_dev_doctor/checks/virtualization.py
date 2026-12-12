"""Report whether Windows detects a hypervisor or firmware virtualization."""

from __future__ import annotations

import json
import subprocess
import sys

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_PROBE = """
$ErrorActionPreference = 'Stop'
$computer = Get-CimInstance -ClassName Win32_ComputerSystem
$cpus = @(Get-CimInstance -ClassName Win32_Processor |
    ForEach-Object { $_.VirtualizationFirmwareEnabled } | Where-Object { $null -ne $_ })
[pscustomobject]@{
    hypervisor = $computer.HypervisorPresent
    firmware = $(if ($cpus.Count) { $cpus -contains $true } else { $null })
} | ConvertTo-Json -Compress
"""


class VirtualizationCheck(BaseCheck):
    id = "virtualization"
    name = "Windows virtualization"
    category = "windows"
    description = "Inspect the Windows hypervisor and CPU firmware virtualization flags."
    order = 100

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        status = Status.INFO
        summary = "Windows virtualization status is unavailable"
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", _PROBE],
                capture_output=True,
                text=True,
                timeout=8,
                check=True,
            )
            fields = json.loads(proc.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            fields = None

        if isinstance(fields, dict):
            hypervisor = fields.get("hypervisor")
            firmware = fields.get("firmware")
            if hypervisor is True:
                status, summary = Status.OK, "Windows detects a running hypervisor"
            elif hypervisor is False and firmware is True:
                summary = "Firmware virtualization is enabled; Windows detects no hypervisor"
            elif hypervisor is False and firmware is False:
                status, summary = Status.WARN, "Windows reports that firmware virtualization is disabled"

        return CheckResult(self.id, self.name, self.category, status, summary)
