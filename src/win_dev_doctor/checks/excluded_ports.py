"""Detect Windows Hyper-V / WSL2 / WinNAT excluded TCP port ranges blocking dev ports."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass

from win_dev_doctor.checks.ports import COMMON_DEV_PORTS
from win_dev_doctor.command_output import decode_command_output
from win_dev_doctor.models import BaseCheck, CheckResult, Status

_RANGE_LINE_RE = re.compile(r"^\s*(\d+)\s+(\d+)(?:\s+(\*))?\s*$")


@dataclass(frozen=True, slots=True)
class ExcludedPortRange:
    """Represents a TCP port exclusion range reported by netsh."""

    start: int
    end: int
    administered: bool = False

    def contains(self, port: int) -> bool:
        return self.start <= port <= self.end

    def format_range(self) -> str:
        suffix = " (administered)" if self.administered else ""
        return f"{self.start}-{self.end}{suffix}"


def parse_excluded_port_ranges(output: str) -> list[ExcludedPortRange]:
    """Parse `netsh interface ipv4 show excludedportrange protocol=tcp` output."""
    ranges: list[ExcludedPortRange] = []
    for line in output.splitlines():
        match = _RANGE_LINE_RE.match(line)
        if not match:
            continue
        start = int(match.group(1))
        end = int(match.group(2))
        if not (0 <= start <= end <= 65535):
            continue
        administered = match.group(3) == "*"
        ranges.append(ExcludedPortRange(start=start, end=end, administered=administered))
    return ranges


def find_blocked_dev_ports(
    ranges: list[ExcludedPortRange],
    dev_ports: frozenset[int] = COMMON_DEV_PORTS,
) -> list[tuple[int, ExcludedPortRange]]:
    """Return sorted `(port, range)` pairs for dev ports inside any excluded range."""
    blocked: list[tuple[int, ExcludedPortRange]] = []
    for port in sorted(dev_ports):
        for port_range in ranges:
            if port_range.contains(port):
                blocked.append((port, port_range))
                break
    return blocked


def _read_excluded_port_output() -> str | None:
    netsh_bin = shutil.which("netsh") or shutil.which("netsh.exe")
    if not netsh_bin:
        return None
    try:
        proc = subprocess.run(
            [netsh_bin, "interface", "ipv4", "show", "excludedportrange", "protocol=tcp"],
            capture_output=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return decode_command_output(proc.stdout)


class ExcludedPortsCheck(BaseCheck):
    id = "excluded-ports"
    name = "Excluded TCP Port Ranges"
    category = "runtime"
    description = (
        "Detect Hyper-V / WSL2 / WinNAT reserved TCP port ranges blocking common dev ports."
    )
    order = 61
    monitored_ports: frozenset[int] = COMMON_DEV_PORTS

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Skipped (Windows-only)",
            )

        output = _read_excluded_port_output()
        if output is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Could not read excluded TCP port ranges (netsh unavailable)",
                fix_hint="Run `netsh interface ipv4 show excludedportrange protocol=tcp` manually.",
            )

        ranges = parse_excluded_port_ranges(output)
        blocked = find_blocked_dev_ports(ranges, self.monitored_ports)

        if blocked:
            blocked_list = ", ".join(str(port) for port, _ in blocked)
            details = [
                f":{port} blocked by reserved range {port_range.format_range()}"
                for port, port_range in blocked
            ]
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary=(
                    f"{len(blocked)} common dev port(s) blocked by Hyper-V/WinNAT: {blocked_list}"
                ),
                details=details,
                fix_hint=(
                    "Restart WinNAT as Administrator (`net stop winnat && net start winnat`) "
                    "or switch your dev server to an unreserved port."
                ),
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"No common dev ports blocked across {len(ranges)} excluded range(s)",
            details=[f"Excluded range: {r.format_range()}" for r in ranges],
        )
