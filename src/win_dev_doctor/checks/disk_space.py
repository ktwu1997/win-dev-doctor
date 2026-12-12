"""Check free space on the Windows system and workspace drives."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import PureWindowsPath

from win_dev_doctor.checks.caches import format_bytes
from win_dev_doctor.models import BaseCheck, CheckResult, Status

MIN_FREE_BYTES = 15 * 1024**3
MIN_FREE_PERCENT = 10
MIN_FREE_TEXT = f"{MIN_FREE_BYTES / 1024**3:g} GB"


class DiskSpaceCheck(BaseCheck):
    id = "disk-space"
    name = "Free Disk Space"
    category = "disk"
    description = "Check free space on the system drive and the current workspace drive."
    order = 71

    def run(self) -> CheckResult:
        result = CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")
        if sys.platform != "win32":
            return result

        system = PureWindowsPath(os.environ.get("SYSTEMDRIVE", "C:"), "/")
        cwd = PureWindowsPath(os.getcwd())
        workspace = PureWindowsPath(cwd.anchor)
        low = []
        unreadable = False
        for drive in dict.fromkeys((system, workspace)):
            try:
                usage = shutil.disk_usage(drive)
            except OSError as exc:
                result.details.append(f"{drive}: could not read free space ({exc})")
                unreadable = True
                continue
            free = usage.free
            result.details.append(f"{drive}: {format_bytes(free)} free of {format_bytes(usage.total)}")
            tripped = []
            if free < MIN_FREE_BYTES:
                tripped.append(f"less than {MIN_FREE_TEXT}")
            if free * 100 < usage.total * MIN_FREE_PERCENT:
                tripped.append(f"less than {MIN_FREE_PERCENT}% of the drive")
            if tripped:
                low.append(f"{drive} ({' and '.join(tripped)})")

        if low:
            result.status = Status.WARN
            result.summary = f"Low free space on {', '.join(low)}"
            result.fix_hint = "Run `wdd clean --dry-run` to preview reclaimable cache space."
        elif unreadable:
            result.summary = "Could not check free space on every drive"
        else:
            result.status = Status.OK
            result.summary = f"At least {MIN_FREE_TEXT} and {MIN_FREE_PERCENT}% free on each drive"
        return result
