"""Discover, measure, and safely clean Windows developer package caches."""

from __future__ import annotations

import math
import os
import stat
import time
from dataclasses import dataclass
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status


@dataclass(slots=True)
class CacheTarget:
    """A known developer cache directory."""

    id: str
    name: str
    path: Path
    size_bytes: int = 0


def format_bytes(num_bytes: int) -> str:
    """Format byte count into human-readable units."""
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{num_bytes} B"


def _cutoff_timestamp(older_than_days: int | None, now: float | None = None) -> float | None:
    if older_than_days is None:
        return None
    current_time = time.time() if now is None else now
    return current_time - (older_than_days * 86400)


def _is_link_like(st: os.stat_result) -> bool:
    """True for symlinks and Windows junctions, which must never be recursed into.

    ``Path.is_symlink()`` reports junctions as plain directories, so the reparse-point
    attribute is checked as well.
    """
    if getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
        return True
    return stat.S_ISLNK(st.st_mode)


def _unlink_link_like(child: Path) -> bool:
    """Remove a link or junction without touching whatever it points at."""
    try:
        child.unlink()
    except OSError:
        try:
            # A junction is removed with rmdir, which drops the reparse point only.
            child.rmdir()
        except OSError:
            return False
    return True


def directory_size(
    path: Path, older_than_days: int | None = None, *, _now: float | None = None
) -> int:
    """Fast, symlink-safe recursive directory size calculation."""
    cutoff = _cutoff_timestamp(older_than_days, _now)
    total = 0
    stack: list[Path] = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        # Never follow a link or junction out of the cache directory.
                        st = entry.stat(follow_symlinks=False)
                        if _is_link_like(st):
                            continue
                        if stat.S_ISREG(st.st_mode):
                            if cutoff is None or st.st_mtime <= cutoff:
                                total += st.st_size
                        elif stat.S_ISDIR(st.st_mode):
                            stack.append(Path(entry.path))
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def _candidate_cache_dirs() -> list[tuple[str, str, Path]]:
    home = Path.home()
    local_app = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    roaming_app = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))

    return [
        ("pip", "pip cache", local_app / "pip" / "Cache"),
        ("uv", "uv cache", local_app / "uv" / "cache"),
        ("npm", "npm cache", local_app / "npm-cache"),
        ("npm-roaming", "npm cache (Roaming)", roaming_app / "npm-cache"),
        ("pnpm", "pnpm store", local_app / "pnpm" / "store"),
        ("yarn", "Yarn cache", local_app / "Yarn" / "Cache"),
        ("cargo", "Cargo registry cache", home / ".cargo" / "registry" / "cache"),
        ("ruff", "Ruff cache", local_app / "ruff"),
        ("mypy", "mypy cache", home / ".mypy_cache"),
        ("nuget", "NuGet HTTP cache", local_app / "NuGet" / "v3-cache"),
        ("gradle", "Gradle cache", home / ".gradle" / "caches"),
    ]


def scan_caches(
    candidates: list[tuple[str, str, Path]] | None = None,
    older_than_days: int | None = None,
    *,
    _now: float | None = None,
) -> list[CacheTarget]:
    """Scan existing developer cache directories and calculate their sizes."""
    targets: list[CacheTarget] = []
    seen_paths: set[str] = set()

    for cache_id, name, path in candidates or _candidate_cache_dirs():
        norm = os.path.normcase(os.path.normpath(str(path)))
        if norm in seen_paths or not path.exists() or not path.is_dir():
            continue
        seen_paths.add(norm)
        size = directory_size(path, older_than_days=older_than_days, _now=_now)
        if size > 0:
            targets.append(CacheTarget(id=cache_id, name=name, path=path, size_bytes=size))

    targets.sort(key=lambda t: t.size_bytes, reverse=True)
    return targets


def _clean_dir_older_than(directory: Path, cutoff: float) -> int:
    """Recursively delete entries older than ``cutoff`` and prune empty subdirectories.

    Links and junctions are removed as links; their targets are never entered.
    """
    failed = 0
    for child in list(directory.iterdir()):
        try:
            st = child.lstat()
        except OSError:
            failed += 1
            continue

        if _is_link_like(st) or stat.S_ISREG(st.st_mode):
            if st.st_mtime <= cutoff and not _unlink_link_like(child):
                failed += 1
        elif stat.S_ISDIR(st.st_mode):
            try:
                had_entries = any(child.iterdir())
            except OSError:
                failed += 1
                continue
            failed += _clean_dir_older_than(child, cutoff)
            try:
                is_empty = not any(child.iterdir())
                if is_empty and (had_entries or st.st_mtime <= cutoff):
                    child.rmdir()
            except OSError:
                failed += 1
    return failed


def clean_cache_dir(
    path: Path, older_than_days: int | None = None, *, _now: float | None = None
) -> tuple[int, int]:
    """Delete contents of a cache directory safely.

    When ``older_than_days`` is set, only files and empty directories not modified
    within the last N days are removed. Links and junctions are unlinked, not followed.

    Returns `(reclaimed_bytes, failed_items)`.
    """
    if not path.exists() or not path.is_dir():
        return (0, 0)

    before = directory_size(path)
    cutoff = _cutoff_timestamp(older_than_days, _now)
    if cutoff is None:
        cutoff = math.inf
    failed = _clean_dir_older_than(path, cutoff)

    after = directory_size(path)
    reclaimed = max(0, before - after)
    return (reclaimed, failed)


class DevCachesCheck(BaseCheck):
    id = "caches"
    name = "Developer Caches"
    category = "disk"
    description = "Measure reclaimable space in pip, uv, npm, pnpm, cargo, gradle, and ruff caches."
    order = 70

    def run(self) -> CheckResult:
        caches = scan_caches()
        if not caches:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.OK,
                summary="No large developer caches found",
            )

        total = sum(c.size_bytes for c in caches)
        details = [f"{c.name} ({c.id}): {format_bytes(c.size_bytes)} — {c.path}" for c in caches[:6]]
        # Warn if caches exceed 2 GB
        status = Status.WARN if total >= 2 * 1024**3 else Status.INFO
        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=status,
            summary=f"{format_bytes(total)} across {len(caches)} cache folder(s)",
            details=details,
            fix_hint="Run `wdd clean --dry-run` to preview or `wdd clean` to reclaim space.",
        )
