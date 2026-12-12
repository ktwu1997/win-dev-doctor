"""Safe remediation helpers for Windows PATH and Git configuration with backup/rollback."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

BACKUP_DIR = Path.home() / ".win-dev-doctor" / "backups"


@dataclass(slots=True)
class PathFixPlan:
    raw_before: str
    raw_after: str
    removed_missing: list[str] = field(default_factory=list)
    removed_duplicates: list[str] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(self.removed_missing or self.removed_duplicates)


@dataclass(slots=True)
class GitFixPlan:
    changes: dict[str, tuple[str | None, str]] = field(default_factory=dict)

    @property
    def has_changes(self) -> bool:
        return bool(self.changes)


@dataclass(slots=True)
class FixSummary:
    path_plan: PathFixPlan | None = None
    git_plan: GitFixPlan | None = None
    backup_file: Path | None = None
    applied: bool = False


def clean_path_entries(raw_path: str) -> PathFixPlan:
    """Drop missing folders and case-insensitive duplicates from a PATH string."""
    entries = [p.strip().strip('"') for p in raw_path.split(os.pathsep) if p.strip().strip('"')]
    kept: list[str] = []
    seen: set[str] = set()
    removed_missing: list[str] = []
    removed_duplicates: list[str] = []

    for entry in entries:
        expanded = os.path.expandvars(entry)
        norm = os.path.normcase(os.path.normpath(expanded))
        if norm in seen:
            removed_duplicates.append(entry)
            continue
        seen.add(norm)
        if not Path(expanded).exists():
            removed_missing.append(entry)
            continue
        kept.append(entry)

    return PathFixPlan(
        raw_before=raw_path,
        raw_after=os.pathsep.join(kept),
        removed_missing=removed_missing,
        removed_duplicates=removed_duplicates,
    )


def read_user_path() -> tuple[str, int] | None:
    """Read HKCU\\Environment\\Path and its registry value type."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ) as key:
            value, reg_type = winreg.QueryValueEx(key, "Path")
            return str(value), int(reg_type)
    except FileNotFoundError:
        return "", winreg.REG_EXPAND_SZ
    except OSError:
        return None


def write_user_path(value: str, reg_type: int | None = None) -> None:
    """Persist HKCU\\Environment\\Path and notify Explorer of the environment change."""
    if sys.platform != "win32":
        raise RuntimeError("User PATH registry editing is only supported on Windows.")
    import ctypes
    import winreg

    target_type = winreg.REG_EXPAND_SZ if reg_type is None else reg_type
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "Path", 0, target_type, value)

    hwnd_broadcast = 0xFFFF
    wm_settingchange = 0x001A
    ctypes.windll.user32.SendMessageTimeoutW(
        hwnd_broadcast, wm_settingchange, 0, "Environment", 0x0002, 2000, None
    )


def _git_get(key: str) -> str | None:
    proc = subprocess.run(
        ["git", "config", "--global", "--get", key],
        capture_output=True,
        text=True,
        timeout=3,
        check=False,
    )
    if proc.returncode == 0:
        return proc.stdout.strip()
    return None


def _git_set(key: str, value: str | None) -> None:
    if value is None:
        subprocess.run(["git", "config", "--global", "--unset", key], check=False, timeout=3)
    else:
        subprocess.run(["git", "config", "--global", key, value], check=True, timeout=3)


def plan_git_fixes() -> GitFixPlan:
    """Build a plan for Windows-recommended global Git settings."""
    if not shutil.which("git"):
        return GitFixPlan()

    changes: dict[str, tuple[str | None, str]] = {}
    longpaths = _git_get("core.longpaths")
    if (longpaths or "").lower() != "true":
        changes["core.longpaths"] = (longpaths, "true")

    autocrlf = _git_get("core.autocrlf")
    if autocrlf is None:
        changes["core.autocrlf"] = (None, "true")

    return GitFixPlan(changes=changes)


def save_backup(
    *,
    user_path: str | None,
    reg_type: int | None,
    git_prev: dict[str, str | None],
    backup_dir: Path = BACKUP_DIR,
) -> Path:
    """Write a timestamped JSON backup before mutating registry or Git config."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = backup_dir / f"backup-{stamp}.json"
    payload = {
        "created_at": stamp,
        "user_path": user_path,
        "user_path_reg_type": reg_type,
        "git_prev": git_prev,
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out


def apply_fixes(
    *,
    dry_run: bool = True,
    fix_path: bool = True,
    fix_git: bool = True,
    backup_dir: Path = BACKUP_DIR,
) -> FixSummary:
    """Preview or apply safe PATH and Git Windows fixes."""
    path_plan: PathFixPlan | None = None
    reg_type: int | None = None
    if fix_path:
        current = read_user_path()
        if current is not None:
            raw_path, reg_type = current
            path_plan = clean_path_entries(raw_path)

    git_plan = plan_git_fixes() if fix_git else None

    has_any = bool((path_plan and path_plan.has_changes) or (git_plan and git_plan.has_changes))
    if dry_run or not has_any:
        return FixSummary(path_plan=path_plan, git_plan=git_plan, applied=False)

    git_prev = {k: old for k, (old, _) in (git_plan.changes.items() if git_plan else {})}
    backup_file = save_backup(
        user_path=path_plan.raw_before if (path_plan and path_plan.has_changes) else None,
        reg_type=reg_type,
        git_prev=git_prev,
        backup_dir=backup_dir,
    )

    if path_plan and path_plan.has_changes:
        write_user_path(path_plan.raw_after, reg_type)

    if git_plan and git_plan.has_changes:
        for key, (_, new_val) in git_plan.changes.items():
            _git_set(key, new_val)

    return FixSummary(
        path_plan=path_plan,
        git_plan=git_plan,
        backup_file=backup_file,
        applied=True,
    )


@dataclass(slots=True)
class BackupInfo:
    name: str
    path: Path
    created_at: datetime | None = None


def list_backups(backup_dir: Path = BACKUP_DIR) -> list[BackupInfo]:
    """Return the timestamped backups created by `apply_fixes`, newest first."""
    if not backup_dir.is_dir():
        return []
    backups: list[BackupInfo] = []
    for path in sorted(backup_dir.glob("backup-*.json"), reverse=True):
        try:
            created = datetime.strptime(path.stem.removeprefix("backup-"), "%Y%m%dT%H%M%SZ")
            created_at: datetime | None = created.replace(tzinfo=timezone.utc)
        except ValueError:
            created_at = None
        backups.append(BackupInfo(name=path.name, path=path, created_at=created_at))
    return backups


def _restore_from(backup: Path) -> None:
    data = json.loads(backup.read_text(encoding="utf-8"))

    if data.get("user_path") is not None:
        write_user_path(data["user_path"], data.get("user_path_reg_type"))

    for key, prev_val in (data.get("git_prev") or {}).items():
        if shutil.which("git"):
            _git_set(key, prev_val)


def restore_backup(name: str, backup_dir: Path = BACKUP_DIR) -> Path:
    """Restore the backup with this exact file name from `backup_dir`."""
    if not name or "/" in name or "\\" in name or ".." in name:
        raise ValueError(f"Invalid backup name {name!r}: give a file name from `wdd fix --list-backups`.")
    match = next((b.path for b in list_backups(backup_dir) if b.name == name), None)
    if match is None:
        raise ValueError(f"No backup named {name!r} in {backup_dir}.")
    _restore_from(match)
    return match


def rollback_last_fix(backup_dir: Path = BACKUP_DIR) -> Path | None:
    """Restore the most recent backup created by `apply_fixes`."""
    if not backup_dir.is_dir():
        return None
    backups = sorted(backup_dir.glob("backup-*.json"))
    if not backups:
        return None

    latest = backups[-1]
    _restore_from(latest)
    return latest
