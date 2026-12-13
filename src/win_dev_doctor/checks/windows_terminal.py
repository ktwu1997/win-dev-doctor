"""Check Windows Terminal settings.json for valid JSON."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status

SETTINGS_RELATIVE_PATH = (
    "Packages",
    "Microsoft.WindowsTerminal_8wekyb3d8bbwe",
    "LocalState",
    "settings.json",
)


class WindowsTerminalCheck(BaseCheck):
    id = "windows-terminal"
    name = "Windows Terminal Settings"
    category = "windows"
    description = "Check that Windows Terminal settings.json contains valid JSON."
    order = 47

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Windows Terminal check skipped on non-Windows.",
            )

        local_app_data = os.environ.get("LOCALAPPDATA")
        if not local_app_data:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Windows Terminal not installed.",
            )

        settings_path = Path(local_app_data, *SETTINGS_RELATIVE_PATH)
        if not settings_path.is_file():
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Windows Terminal not installed.",
            )

        try:
            text = settings_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            # Notepad and older Terminal builds save settings.json as UTF-16 LE with a BOM.
            try:
                text = settings_path.read_text(encoding="utf-16")
            except (OSError, UnicodeDecodeError) as exc:
                return CheckResult(
                    self.id,
                    self.name,
                    self.category,
                    Status.FAIL,
                    f"Cannot read Windows Terminal settings.json at {settings_path}: {exc}",
                )
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.FAIL,
                f"Invalid Windows Terminal settings.json at {settings_path}: {exc}",
            )
        except OSError as exc:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"Could not read Windows Terminal settings.json at {settings_path}: {exc}",
            )

        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.OK,
            f"Windows Terminal settings.json is valid: {settings_path}",
        )
