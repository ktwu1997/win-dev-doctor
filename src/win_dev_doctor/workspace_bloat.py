"""Find known build and dependency directories under a workspace root."""

from __future__ import annotations

import os
import shutil
import stat
import time
from dataclasses import dataclass
from pathlib import Path

_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
_TARGET_KINDS = {
    "node_modules": "Node dependencies",
    ".venv": "Python environment",
    "venv": "Python environment",
    "target": "Build output",
    "build": "Build output",
    ".gradle": "Gradle cache",
    "__pycache__": "Python cache",
}


@dataclass(frozen=True, slots=True)
class WorkspaceCache:
    path: Path
    kind: str
    size_bytes: int
    modified: float
    age_days: int
    identity: tuple[int, int]


def _is_link(metadata: os.stat_result) -> bool:
    return stat.S_ISLNK(metadata.st_mode) or bool(getattr(metadata, "st_file_attributes", 0) & _REPARSE_POINT)


def _entries(directory: Path) -> list[tuple[Path, os.stat_result]]:
    with os.scandir(directory) as scan:
        return [(Path(entry.path), entry.stat(follow_symlinks=False)) for entry in scan]


def _measure(root: Path, metadata: os.stat_result) -> tuple[int, float]:
    size, modified = 0, metadata.st_mtime
    remaining = [root]
    while remaining:
        for path, info in _entries(remaining.pop()):
            if _is_link(info):
                continue
            modified = max(modified, info.st_mtime)
            if stat.S_ISDIR(info.st_mode):
                remaining.append(path)
            elif stat.S_ISREG(info.st_mode):
                size += info.st_size
    return size, modified


def scan_workspace(root: Path, *, older_than: int | None = None) -> list[WorkspaceCache]:
    """Find independent cleanup candidates and sort by descending reclaimable size."""
    absolute_root = root.resolve(strict=True)
    now = time.time()
    remaining = [absolute_root]
    caches = []
    while remaining:
        directory = remaining.pop()
        try:
            entries = _entries(directory)
        except OSError:
            if directory == absolute_root:
                raise
            continue
        for path, metadata in entries:
            name = path.name.lower()
            if not stat.S_ISDIR(metadata.st_mode) or _is_link(metadata) or name == ".git":
                continue
            if name not in _TARGET_KINDS:
                remaining.append(path)
                continue
            try:
                # Windows DirEntry.stat may omit the file ID used to recheck removals.
                metadata = path.lstat()
                if not stat.S_ISDIR(metadata.st_mode) or _is_link(metadata):
                    continue
                size, modified = _measure(path, metadata)
            except OSError:
                continue
            age_days = max(0, int((now - modified) // 86400))
            if older_than is None or age_days >= older_than:
                identity = (metadata.st_dev, metadata.st_ino)
                caches.append(WorkspaceCache(path, _TARGET_KINDS[name], size, modified, age_days, identity))
    return sorted(caches, key=lambda item: (-item.size_bytes, item.path.as_posix()))


def remove_workspace_cache(root: Path, cache: WorkspaceCache) -> None:
    """Remove only an unchanged candidate below its original workspace root."""
    absolute_root = root.resolve(strict=True)
    path = cache.path
    metadata = path.lstat()
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or _is_link(metadata)
        or path == absolute_root
        or not path.is_relative_to(absolute_root)
        or path.resolve(strict=True) != path
        or (metadata.st_dev, metadata.st_ino) != cache.identity
    ):
        raise ValueError("Candidate no longer matches the scanned workspace directory")
    if _measure(path, metadata) != (cache.size_bytes, cache.modified):
        raise ValueError("Candidate changed after the scan")
    shutil.rmtree(path)
