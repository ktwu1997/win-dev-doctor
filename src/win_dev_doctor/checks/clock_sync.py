"""Check Windows Time service status and its reported clock offset."""

from __future__ import annotations

import re
import subprocess
import sys

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_SERVICE_QUERY = "$s = Get-Service W32Time -ErrorAction Stop; $s.StartType.ToString(); $s.Status.ToString()"
_PHASE_OFFSET = re.compile(r"^\s*Phase Offset\s*:\s*([+-]?\d+(?:[.,]\d+)?)\s*s\s*$", re.I | re.M)
_WARN_OFFSET_SECONDS = 5.0


def _read_windows_time(args: list[str]) -> str:
    try:
        proc = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout if proc.returncode == 0 else ""


class ClockSyncCheck(BaseCheck):
    id = "clock-sync"
    name = "Windows clock synchronization"
    category = "windows"
    description = "Check whether Windows Time is disabled or reports a significant phase offset."
    order = 99

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        raw = _read_windows_time(["powershell", "-NoProfile", "-NonInteractive", "-Command", _SERVICE_QUERY])
        service = [line.strip() for line in raw.splitlines() if line.strip()]
        if len(service) != 2:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Windows Time status is unavailable"
            )
        start_type, state = service
        if start_type == "Disabled":
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "Windows Time service is disabled",
                fix_hint="Review the time synchronization policy for this device.",
            )
        if state != "Running":
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Windows Time service is not running"
            )

        output = _read_windows_time(["w32tm", "/query", "/status", "/verbose"])
        match = _PHASE_OFFSET.search(output)
        if not match:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Windows Time is running; phase offset is unavailable",
            )
        offset = float(match.group(1).replace(",", "."))
        status = Status.WARN if abs(offset) > _WARN_OFFSET_SECONDS else Status.OK
        return CheckResult(
            self.id, self.name, self.category, status, f"Windows Time reports a {offset:+g} s phase offset"
        )
