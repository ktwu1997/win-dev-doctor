"""Summarize recent development-tool crashes without exposing event details."""

from __future__ import annotations

import ntpath
import subprocess
import sys
from collections import Counter
from xml.etree import ElementTree

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_TOOLS = frozenset({"python.exe", "node.exe", "rustc.exe", "cl.exe"})
_QUERY = (
    "*[System[Provider[@Name='Application Error'] and EventID=1000 and "
    "TimeCreated[timediff(@SystemTime) <= 86400000]]]"
)
_EVENT_LIMIT = 200


class RecentCrashesCheck(BaseCheck):
    id = "recent-crashes"
    name = "Recent developer tool crashes"
    category = "windows"
    description = (
        "Count development-tool application crashes in the Windows event log over the last 24 hours."
    )
    order = 102
    deep = True

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        try:
            proc = subprocess.run(
                [
                    "wevtutil",
                    "qe",
                    "Application",
                    f"/q:{_QUERY}",
                    "/rd:true",
                    "/f:xml",
                    "/e:Events",
                    f"/c:{_EVENT_LIMIT}",
                ],
                capture_output=True,
                timeout=8,
                check=True,
            )
            root = ElementTree.fromstring(proc.stdout) if proc.stdout.strip() else None
        except (OSError, subprocess.SubprocessError, ElementTree.ParseError):
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Windows application log could not be read"
            )

        counts: Counter[str] = Counter()
        events = root.findall(".//{*}Event") if root is not None else []
        for event in events:
            app = event.findtext("{*}EventData/{*}Data[@Name='AppName']") or ""
            executable = ntpath.basename(app).strip().casefold()
            if executable in _TOOLS:
                counts[executable] += 1
        if counts:
            details = [f"{tool}: {count}" for tool, count in sorted(counts.items())]
            return CheckResult(
                self.id, self.name, self.category, Status.WARN, "Recent developer tool crashes found", details
            )
        if len(events) >= _EVENT_LIMIT:
            summary = f"No developer tool crashes in the latest {_EVENT_LIMIT} application errors"
            return CheckResult(self.id, self.name, self.category, Status.INFO, summary)
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.OK,
            "No developer tool crashes found in the last 24 hours",
        )
