"""Check the active Windows console encoding used by command-line tools."""

from __future__ import annotations

import os
import re
import subprocess
import sys

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _console_code_page() -> int | None:
    """Read the final code page number without relying on the chcp message language."""
    try:
        proc = subprocess.run(
            [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "chcp"],
            capture_output=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(rb"\b([0-9]{3,5})\s*$", proc.stdout) if proc.returncode == 0 else None
    return int(match[1]) if match else None


class EncodingCheck(BaseCheck):
    id = "encoding"
    name = "Windows console encoding"
    category = "windows"
    description = "Check the Windows console code page and Python UTF-8 mode."
    order = 23

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")
        env = os.environ.get("PYTHONUTF8")
        source = f"PYTHONUTF8={env}" if env in ("0", "1") else "PYTHONUTF8 not set to 0 or 1"
        mode = "on" if sys.flags.utf8_mode else "off"
        details = [f"Python UTF-8 mode is {mode} ({source})"]
        code_page = _console_code_page()
        if code_page is None:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Console code page is unavailable",
                details,
            )
        if code_page == 65001:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.OK,
                "Console uses UTF-8 (code page 65001)",
                details,
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN,
            f"Console uses legacy code page {code_page}",
            details,
            fix_hint=(
                "Run chcp 65001 in the current console before launching tools that expect UTF-8. "
                "For a new Python process that needs UTF-8 mode, set PYTHONUTF8=1."
            ),
        )
