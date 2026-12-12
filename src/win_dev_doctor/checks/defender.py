"""Check whether common dev folders are excluded from Windows Defender scans."""

from __future__ import annotations

import ntpath
import os
import subprocess
import sys
from pathlib import Path

from win_dev_doctor.command_output import decode_command_output
from win_dev_doctor.models import BaseCheck, CheckResult, Status

# Folders under the user's home where dev work usually lives.
_DEV_FOLDER_NAMES = (
    "source",
    "repos",
    "dev",
    "projects",
    "code",
    "src",
    ".cargo",
    ".rustup",
)

_PS_COMMAND = (
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
    "Get-MpPreference | Select-Object -ExpandProperty ExclusionPath"
)


def _classify_failure(stderr: str) -> str:
    text = stderr.lower()
    if "0x800106ba" in text:
        return "Defender service isn't running (another antivirus may be active)"
    if "0x80070005" in text or "unauthorizedaccessexception" in text or "must be an administrator" in text:
        return "Run as Administrator to read Defender exclusions"
    if "commandnotfoundexception" in text or "not recognized" in text or "cannot find" in text:
        return "Defender PowerShell module not available"
    return "Could not read Defender exclusions"


def _read_exclusions() -> tuple[list[str] | None, str]:
    """Return (paths, reason). paths is None if they cannot be read."""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_COMMAND],
            capture_output=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, "PowerShell not found or timed out"
    if proc.returncode != 0:
        return None, _classify_failure(decode_command_output(proc.stderr or proc.stdout))
    lines = [line.strip() for line in decode_command_output(proc.stdout).splitlines() if line.strip()]
    # Without admin rights Defender answers with an "N/A: Must be an
    # administrator..." placeholder instead of the real list.
    if any(line.upper().startswith("N/A") for line in lines):
        return None, "Run as Administrator to read Defender exclusions"
    return lines, ""


def _dev_folders() -> list[Path]:
    """Common dev folders that actually exist under the user's home."""
    home = Path.home()
    return [home / name for name in _DEV_FOLDER_NAMES if (home / name).is_dir()]


def _looks_windows_path(value: str) -> bool:
    drive_path = len(value) >= 3 and value[1] == ":" and value[2] in "\\/" and value[0].isalpha()
    return drive_path or value.startswith("\\\\")


def _norm(path: str | Path, *, windows: bool = False) -> str:
    raw = str(path)
    if windows or _looks_windows_path(raw):
        return ntpath.normcase(ntpath.normpath(raw))
    return os.path.normcase(os.path.normpath(raw))


def _is_excluded(folder: Path, exclusions: list[str]) -> bool:
    """True if the folder, or one of its parents, is on the exclusion list."""
    for exclusion in exclusions:
        windows = _looks_windows_path(str(folder)) or _looks_windows_path(exclusion)
        separator = "\\" if windows else os.sep
        target = _norm(folder, windows=windows)
        base = _norm(exclusion, windows=windows).rstrip("\\/") + separator
        if target + separator == base or target.startswith(base):
            return True
    return False


class DefenderExclusionsCheck(BaseCheck):
    id = "defender"
    name = "Defender Exclusions"
    category = "performance"
    description = "Check whether dev folders have Windows Defender exclusions."
    order = 80

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Skipped (Windows-only)",
            )

        exclusions, reason = _read_exclusions()
        if exclusions is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary=reason,
                details=[
                    "Reading the list needs an Administrator PowerShell, and "
                    "Windows Defender must be the active antivirus."
                ],
            )

        folders = _dev_folders()
        if not folders:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="No common dev folders found",
            )

        missing = [f for f in folders if not _is_excluded(f, exclusions)]
        if not missing:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.OK,
                summary=f"All {len(folders)} dev folders are excluded from Defender",
            )

        commands = "; ".join(f'Add-MpPreference -ExclusionPath "{f}"' for f in missing)
        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.WARN,
            summary=(
                f"{len(missing)} of {len(folders)} dev folders "
                "are not excluded from Defender"
            ),
            details=[str(f) for f in missing],
            fix_hint=(
                f"Run in Admin PowerShell: {commands}. "
                "Exclusions reduce malware scanning, so only add folders you trust."
            ),
        )
