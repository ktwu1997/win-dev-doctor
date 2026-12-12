"""Look for Windows Dev Drive volumes using read-only volume queries."""

from __future__ import annotations

import re
import subprocess
import sys

import psutil

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_DEV_DRIVE = re.compile(
    r"\bis\s+(?:an?\s+)?(?:(?:trusted|untrusted)\s+)?(?:developer volume|dev drive)\b", re.I
)
_NOT_DEV_DRIVE = re.compile(r"\bis\s+not\s+(?:an?\s+)?(?:developer volume|dev drive)\b", re.I)


def _dev_drive_status(volume: str) -> bool | None:
    try:
        proc = subprocess.run(
            ["fsutil", "devdrv", "query", volume],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=4,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    if _NOT_DEV_DRIVE.search(proc.stdout):
        return False
    if _DEV_DRIVE.search(proc.stdout):
        return True
    return None


class DevDriveCheck(BaseCheck):
    id = "dev-drive"
    name = "Windows Dev Drive"
    category = "windows"
    description = "Check local ReFS volumes for Windows Dev Drive configuration."
    order = 104

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        try:
            partitions = psutil.disk_partitions()
        except OSError:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Local volumes could not be listed"
            )
        candidates = {part.mountpoint for part in partitions if part.fstype.lower() == "refs"}
        confirmed = []
        unknown = []
        for mount in sorted(candidates):
            status = _dev_drive_status(mount)
            if status is True:
                confirmed.append(mount)
            elif status is None:
                unknown.append(mount)

        details = [f"Dev Drive: {mount}" for mount in confirmed]
        details.extend(f"Status unavailable: {mount}" for mount in unknown)
        if confirmed:
            return CheckResult(
                self.id, self.name, self.category, Status.OK, "Windows Dev Drive detected", details
            )
        if unknown:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Dev Drive could not be verified", details
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.INFO,
            "No Windows Dev Drive detected",
            fix_hint="A Windows Dev Drive can improve performance for active repositories and build caches.",
        )
