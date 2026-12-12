"""Measure stale files under the Windows TEMP directory."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from win_dev_doctor.checks.caches import directory_size, format_bytes
from win_dev_doctor.models import BaseCheck, CheckResult, Status

_STALE_DAYS = 30
_WARN_BYTES = 2 * 1024**3


class TempBloatCheck(BaseCheck):
    id = "temp-bloat"
    name = "Stale temporary files"
    category = "performance"
    description = "Check the disk usage of files in Windows TEMP that are at least 30 days old."
    order = 94

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        configured = os.environ.get("TEMP")
        if not configured or not Path(configured).is_absolute() or not Path(configured).is_dir():
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Windows TEMP directory is unavailable"
            )

        stale = directory_size(Path(configured), older_than_days=_STALE_DAYS)
        status = Status.WARN if stale > _WARN_BYTES else Status.OK
        return CheckResult(
            self.id,
            self.name,
            self.category,
            status,
            f"Windows TEMP has {format_bytes(stale)} of files at least {_STALE_DAYS} days old",
            fix_hint="Review temporary files in Windows Storage settings." if status is Status.WARN else None,
        )
