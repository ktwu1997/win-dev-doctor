"""PATH environment variable diagnostics: missing dirs, duplicates, and binary shadows."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass, field
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status
from win_dev_doctor.path_norm import PathKey, path_key
from win_dev_doctor.tool_lookup import split_path_entries

WATCHED_BINARIES = (
    "python.exe",
    "python3.exe",
    "pip.exe",
    "node.exe",
    "npm.cmd",
    "git.exe",
    "uv.exe",
    "cargo.exe",
    "go.exe",
)


@dataclass(slots=True)
class PathReport:
    """Detailed breakdown of the current PATH variable."""

    entries: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    shadows: dict[str, list[str]] = field(default_factory=dict)


def inspect_path(path_env: str | None = None) -> PathReport:
    """Inspect PATH entries for missing dirs, duplicates, and shadowed executables."""
    raw = os.environ.get("PATH", "") if path_env is None else path_env
    sep = os.pathsep
    entries = split_path_entries(raw, sep)

    seen: set[PathKey] = set()
    missing: list[str] = []
    duplicates: list[str] = []
    unique_existing: list[Path] = []

    for entry in entries:
        path_obj = Path(os.path.expandvars(entry))
        try:
            info = path_obj.stat()
        except OSError:
            info = None
        key = path_key(entry, info)
        if key in seen:
            duplicates.append(entry)
            continue
        seen.add(key)

        if info is None:
            missing.append(entry)
        elif stat.S_ISDIR(info.st_mode):
            unique_existing.append(path_obj)

    shadows: dict[str, list[str]] = {}
    for binary in WATCHED_BINARIES:
        hits: list[str] = []
        for directory in unique_existing:
            candidate = directory / binary
            if candidate.is_file():
                hits.append(str(candidate))
        if len(hits) > 1:
            shadows[binary] = hits

    return PathReport(
        entries=entries,
        missing=missing,
        duplicates=duplicates,
        shadows=shadows,
    )


class PathHealthCheck(BaseCheck):
    id = "path"
    name = "PATH Health"
    category = "environment"
    description = "Detect missing folders, duplicate entries, and shadowed dev binaries in PATH."
    order = 10

    def run(self) -> CheckResult:
        report = inspect_path()
        details: list[str] = []

        if report.missing:
            details.append(f"Missing directories ({len(report.missing)}): " + ", ".join(report.missing[:5]))
        if report.duplicates:
            dups = ", ".join(report.duplicates[:5])
            details.append(f"Duplicate entries ({len(report.duplicates)}): {dups}")
        for binary, locations in report.shadows.items():
            details.append(f"Multiple `{binary}` found: " + " -> ".join(locations[:3]))

        issues = len(report.missing) + len(report.duplicates) + len(report.shadows)
        if issues == 0:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.OK,
                summary=f"{len(report.entries)} PATH entries, all valid and unique",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.WARN,
            summary=(
                f"{len(report.missing)} missing, {len(report.duplicates)} duplicates, "
                f"{len(report.shadows)} shadowed binaries"
            ),
            details=details,
            fix_hint=(
                "Run `wdd path` for full breakdown and clean unused entries "
                "in System Environment Variables."
            ),
        )
