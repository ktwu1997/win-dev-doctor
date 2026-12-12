"""Warn about workspaces under a configured OneDrive root."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_SHELL_FOLDERS_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"


def _workspace_folders() -> dict[str, Path]:
    import winreg

    folders = {"Current directory": Path.cwd()}
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SHELL_FOLDERS_KEY)
    except OSError:
        return folders

    with key:
        for label, value_name in (("Desktop", "Desktop"), ("Documents", "Personal")):
            try:
                value, _ = winreg.QueryValueEx(key, value_name)
            except OSError:
                continue
            if isinstance(value, str):
                path = Path(os.path.expandvars(value))
                if path.is_absolute():
                    folders[label] = path
    return folders


class OneDriveCheck(BaseCheck):
    id = "onedrive"
    name = "OneDrive workspace location"
    category = "performance"
    description = "Check whether the current directory, Desktop, or Documents is inside OneDrive."
    order = 87

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        roots = set()
        for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            value = os.environ.get(name)
            if value and Path(value).is_absolute():
                roots.add(Path(value).resolve())
        if not roots:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "No OneDrive path is configured"
            )

        synced = [
            label
            for label, folder in _workspace_folders().items()
            if any(folder.resolve().is_relative_to(root) for root in roots)
        ]
        if not synced:
            return CheckResult(
                self.id, self.name, self.category, Status.OK, "Checked folders are outside OneDrive"
            )

        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN,
            "Development workspace folders are under OneDrive",
            synced,
            fix_hint="Keep active repositories and their build caches in a local directory outside OneDrive.",
        )
