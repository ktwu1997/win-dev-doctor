"""Detect Windows servicing and installer reboot indicators."""

from __future__ import annotations

import sys

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_INDICATORS = (
    (
        "Component Based Servicing",
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
        None,
    ),
    (
        "Windows Update",
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
        None,
    ),
    (
        "Pending file rename operations",
        r"SYSTEM\CurrentControlSet\Control\Session Manager",
        "PendingFileRenameOperations",
    ),
)


class PendingRebootCheck(BaseCheck):
    id = "pending-reboot"
    name = "Pending Windows reboot"
    category = "windows"
    description = "Inspect registry indicators that a Windows reboot may be needed before installing tools."
    order = 88

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Skipped (Windows-only)")

        import winreg

        pending = []
        unavailable = []
        for label, path, value_name in _INDICATORS:
            try:
                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY
                ) as key:
                    if value_name is None:
                        pending.append(label)
                        continue
                    entries, kind = winreg.QueryValueEx(key, value_name)
                    if kind != winreg.REG_MULTI_SZ:
                        unavailable.append(label)
                    elif any(entries):
                        pending.append(label)
            except FileNotFoundError:
                continue
            except OSError:
                unavailable.append(label)

        details = pending + [f"Could not read: {label}" for label in unavailable]
        if pending:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "Windows reports a pending reboot",
                details,
                fix_hint="Restart Windows when convenient and retry the installer or SDK setup.",
            )
        if unavailable:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Reboot status could not be verified", details
            )
        return CheckResult(self.id, self.name, self.category, Status.OK, "No pending reboot indicators found")
