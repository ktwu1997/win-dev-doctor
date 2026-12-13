"""Check Windows Subsystem for Linux (WSL) installation and distros."""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Literal

from win_dev_doctor.command_output import decode_command_output
from win_dev_doctor.models import BaseCheck, CheckResult, Status

# `wsl.exe --list` can take a while when the WSL service has to start, but it must never
# hang a whole `wdd check` run; every wsl.exe call in this module is bounded.
_WSL_LIST_TIMEOUT = 10.0

WslStatus = Literal["missing", "ready", "empty", "timeout", "error"]

# `wsl --list --quiet` prints a sentence instead of an empty list when nothing is installed,
# localized by the Windows display language.
_NO_DISTRO_MARKERS = (
    "no installed distribution",
    "no distributions",
    "没有安装任何",
    "未安装任何",
    "не установлено",
    "nicht installiert",
    "aucune distribution",
    "non è stata installata",
    "インストールされていません",
    "설치되어 있지 않습니다",
)


@dataclass(frozen=True)
class WslProbe:
    """Outcome of a bounded, side-effect-free `wsl.exe --list` probe."""

    status: WslStatus
    distros: tuple[str, ...] = ()

    @property
    def installed(self) -> bool:
        return self.status in {"ready", "empty"}


def _is_no_distro_message(line: str) -> bool:
    lowered = line.casefold()
    if any(marker in lowered for marker in _NO_DISTRO_MARKERS):
        return True
    # Fallback for languages not listed above: the sentence ends in sentence punctuation,
    # while a distro name such as `Ubuntu-24.04` does not.
    return line.endswith((".", "。", "!", "！", ";", "；"))


def probe_wsl() -> WslProbe:
    """List installed distros with a timeout, without launching or probing any distro.

    Only `--list --quiet` is passed — never `-d/--distribution` or a command to run inside
    a distro — so a stopped distro is never started as a side effect of a health check.
    """
    wsl_bin = shutil.which("wsl.exe") or shutil.which("wsl")
    if not wsl_bin:
        return WslProbe("missing")
    try:
        proc = subprocess.run(
            [wsl_bin, "--list", "--quiet"],
            capture_output=True,
            timeout=_WSL_LIST_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return WslProbe("timeout")
    except (OSError, subprocess.SubprocessError):
        return WslProbe("error")
    if proc.returncode != 0:
        return WslProbe("empty")
    text = decode_command_output(proc.stdout)
    names = tuple(
        line.strip()
        for line in text.splitlines()
        if line.strip() and not _is_no_distro_message(line.strip())
    )
    return WslProbe("ready" if names else "empty", names)


def list_wsl_distros() -> list[str] | None:
    """Return installed WSL distro names, or None if WSL is not installed."""
    probe = probe_wsl()
    if probe.status == "missing":
        return None
    return list(probe.distros)


class WslCheck(BaseCheck):
    id = "wsl"
    name = "WSL2 Status"
    category = "windows"
    description = "Check whether WSL is available and list installed Linux distributions."
    order = 50

    def run(self) -> CheckResult:
        if sys.platform != "win32":
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Skipped (Windows-only)",
            )

        probe = probe_wsl()
        if probe.status == "missing":
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="WSL not installed",
                fix_hint="Install with `wsl --install` if you need Linux tooling.",
            )
        if probe.status == "timeout":
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary=f"WSL did not answer `--list` within {_WSL_LIST_TIMEOUT:.0f}s",
                fix_hint=(
                    "Run `wsl --status` in a terminal; "
                    "a slow `wslservice` startup hides the distro list."
                ),
            )
        if probe.status == "error":
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="WSL present, but `wsl --list` could not be run",
                fix_hint="Run `wsl --list --quiet` in a terminal to see the failure.",
            )
        if probe.status == "empty":
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="WSL present, but no Linux distros installed",
                fix_hint="Run `wsl --install -d Ubuntu` to add a distro.",
            )
        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"WSL ready with {len(probe.distros)} distro(s): {', '.join(probe.distros[:4])}",
            details=list(probe.distros),
        )
