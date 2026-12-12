"""Detect the Scoop package manager, its shims directory on PATH, and broken shims."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status

MAX_LISTED_SHIMS = 10


def _scoop_root() -> Path | None:
    configured = os.environ.get("SCOOP", "").strip().strip('"')
    root = Path(configured) if configured else Path.home() / "scoop"
    return root if root.is_dir() else None


def _normalize(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.expandvars(path.strip().strip('"'))))


def _on_path(directory: Path) -> bool:
    target = _normalize(str(directory))
    return any(
        _normalize(entry) == target for entry in os.environ.get("PATH", "").split(os.pathsep) if entry.strip()
    )


def _shim_target(shim: Path) -> str | None:
    try:
        text = shim.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip().lower() == "path":
            return value.strip().strip('"') or None
    return None


def _broken_shims(shims: Path) -> list[str]:
    try:
        files = sorted(shims.glob("*.shim"))
    except OSError:
        return []
    broken = []
    for shim in files:
        target = _shim_target(shim)
        if target and not os.path.exists(os.path.expandvars(target)):
            broken.append(f"{shim.stem} -> {target}")
    return broken


def _capped(lines: list[str]) -> list[str]:
    if len(lines) <= MAX_LISTED_SHIMS:
        return lines
    return [*lines[:MAX_LISTED_SHIMS], f"... and {len(lines) - MAX_LISTED_SHIMS} more"]


class ScoopCheck(BaseCheck):
    id = "scoop"
    name = "Scoop"
    category = "toolchain"
    description = "Check that Scoop's shims directory is on PATH and that its shims point to existing apps."
    order = 85

    def run(self) -> CheckResult:
        root = _scoop_root()
        if root is None:
            if shutil.which("scoop"):
                return CheckResult(self.id, self.name, self.category, Status.OK, "Scoop is available on PATH")
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "Scoop is not on PATH (skipped)"
            )

        shims = root / "shims"
        broken = _broken_shims(shims)
        if not _on_path(shims):
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"Scoop is installed at {root}, but its shims directory is not on PATH",
                details=_capped(broken),
                fix_hint=f"Add `{shims}` to your user PATH and reopen the terminal.",
            )
        if broken:
            noun = "shim points" if len(broken) == 1 else "shims point"
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"{len(broken)} Scoop {noun} to a missing program",
                details=_capped(broken),
                fix_hint=(
                    "Run `scoop reset <app>` for apps that are still installed, "
                    f"or delete the leftover shim files for removed apps from `{shims}`."
                ),
            )
        return CheckResult(self.id, self.name, self.category, Status.OK, "Scoop is available on PATH")
