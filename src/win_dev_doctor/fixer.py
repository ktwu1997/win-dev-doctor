"""Safe remediation helpers for Windows PATH, Git and `.wslconfig` settings with backup/rollback."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import psutil

from win_dev_doctor.path_norm import path_key

BACKUP_DIR = Path.home() / ".win-dev-doctor" / "backups"

# Registry value types; same numbers as winreg.REG_SZ / winreg.REG_EXPAND_SZ, repeated here
# because winreg only exists on Windows while the pure planning helpers are testable anywhere.
REG_SZ = 1
REG_EXPAND_SZ = 2

# `%NAME%` references that Windows expands when it builds the logon environment block.
_VAR_TOKEN = re.compile(r"%[^%]+%")


def has_variables(value: str) -> bool:
    """True when a PATH string still carries unexpanded `%NAME%` references."""
    return bool(_VAR_TOKEN.search(value or ""))


def registry_type_for(value: str, reg_type: int | None) -> int:
    """Pick the value type the text needs: `%VARS%` only expand when stored as REG_EXPAND_SZ."""
    if has_variables(value):
        return REG_EXPAND_SZ
    return REG_EXPAND_SZ if reg_type is None else int(reg_type)



@dataclass(slots=True)
class PathFixPlan:
    raw_before: str
    raw_after: str
    removed_missing: list[str] = field(default_factory=list)
    removed_duplicates: list[str] = field(default_factory=list)
    kept_unresolved: list[str] = field(default_factory=list)
    reg_type_before: int | None = None
    reg_type_after: int | None = None

    @property
    def type_change(self) -> bool:
        """True when the PATH has to be re-stored under a different registry value type."""
        return (
            self.reg_type_before is not None
            and self.reg_type_after is not None
            and self.reg_type_after != self.reg_type_before
        )

    @property
    def has_changes(self) -> bool:
        return bool(self.removed_missing or self.removed_duplicates or self.type_change)


@dataclass(slots=True)
class GitFixPlan:
    changes: dict[str, tuple[str | None, str]] = field(default_factory=dict)

    @property
    def has_changes(self) -> bool:
        return bool(self.changes)


@dataclass(slots=True)
class WslConfigPlan:
    path: Path
    original: str | None
    updated: str
    added: list[tuple[str, str, str]] = field(default_factory=list)
    kept: list[tuple[str, str, str]] = field(default_factory=list)
    error: str | None = None

    @property
    def has_changes(self) -> bool:
        return bool(self.added) and self.error is None


@dataclass(slots=True)
class FixSummary:
    path_plan: PathFixPlan | None = None
    git_plan: GitFixPlan | None = None
    wslconfig_plan: WslConfigPlan | None = None
    backup_file: Path | None = None
    applied: bool = False


def clean_path_entries(raw_path: str) -> PathFixPlan:
    """Drop missing folders and case-insensitive duplicates, keeping `%VARIABLES%` verbatim."""
    entries = [p.strip().strip('"') for p in raw_path.split(os.pathsep) if p.strip().strip('"')]
    kept: list[str] = []
    seen: set[str] = set()
    removed_missing: list[str] = []
    removed_duplicates: list[str] = []
    kept_unresolved: list[str] = []

    for entry in entries:
        expanded = os.path.expandvars(
            re.sub(r"%([^%]+)%", lambda m: os.environ.get(m.group(1), m.group(0)), entry)
        )
        key = path_key(entry)
        if key in seen:
            removed_duplicates.append(entry)
            continue
        seen.add(key)
        if has_variables(expanded):
            # A variable this process cannot resolve (it is still in the registry text, or
            # it is only defined for the logon session). Windows expands it at logon, so the
            # folder cannot be judged missing here: keep the raw entry and say why.
            kept_unresolved.append(entry)
            kept.append(entry)
            continue
        if not Path(expanded).exists():
            removed_missing.append(entry)
            continue
        kept.append(entry)

    return PathFixPlan(
        raw_before=raw_path,
        raw_after=os.pathsep.join(kept),
        removed_missing=removed_missing,
        removed_duplicates=removed_duplicates,
        kept_unresolved=kept_unresolved,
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
        return "", REG_EXPAND_SZ
    except OSError:
        return None


def write_user_path(value: str, reg_type: int | None = None) -> None:
    """Persist HKCU\\Environment\\Path, keeping `%VARIABLES%` expandable, and notify Explorer."""
    if sys.platform != "win32":
        raise RuntimeError("User PATH registry editing is only supported on Windows.")
    import ctypes
    import winreg

    # Keep the declared type when the text needs nothing else (a REG_SZ PATH stays REG_SZ),
    # but never store `%USERPROFILE%`-style text as REG_SZ: Windows would hand the literal
    # string to processes instead of expanding it.
    target_type = registry_type_for(value, reg_type)
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE | winreg.KEY_READ
    ) as key:
        winreg.SetValueEx(key, "Path", 0, target_type, value)
        stored_value, stored_type = winreg.QueryValueEx(key, "Path")
        if str(stored_value) != value or int(stored_type) != target_type:
            raise RuntimeError(
                f"HKCU\\Environment\\Path did not round-trip: wanted type {target_type}, "
                f"got {int(stored_type)} for {stored_value!r}"
            )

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


# Keys and allowed values: https://learn.microsoft.com/en-us/windows/wsl/wsl-config
# (`memory` and `swap` live in [wsl2]; `autoMemoryReclaim` and `sparseVhd` in [experimental]).
WSLCONFIG_MEMORY_CAP_GB = 8
_WSL_SECTION_RE = re.compile(r"\[\s*([^\]]+?)\s*\]\s*(?:[#;].*)?")
_WSL_KEY_RE = re.compile(r"([^=#;\[\s][^=]*?)\s*=\s*(.*)")


def wslconfig_path() -> Path:
    """Return `%USERPROFILE%\\.wslconfig`, the per-user WSL 2 settings file."""
    return Path(os.environ.get("USERPROFILE") or Path.home()) / ".wslconfig"


def _total_memory_bytes() -> int:
    return int(psutil.virtual_memory().total)


def wslconfig_defaults(total_memory: int) -> list[tuple[str, str, str]]:
    """Recommended (section, key, value) entries for a host with `total_memory` bytes of RAM.

    `memory` is half of the host RAM (WSL's own default) rounded down to whole GB, capped at
    WSLCONFIG_MEMORY_CAP_GB and at least 1GB. `swap` is 25% of that `memory` value rounded up to whole
    GB. The 8GB cap and this swap rule are win-dev-doctor's own defaults, not WSL's: WSL's default
    swap is 25% of the host RAM, so on large hosts this sets a much smaller swap file.
    """
    memory_gb = max(1, min(WSLCONFIG_MEMORY_CAP_GB, total_memory // 2 // 1024**3))
    swap_gb = math.ceil(memory_gb / 4)
    return [
        ("wsl2", "memory", f"{memory_gb}GB"),
        ("wsl2", "swap", f"{swap_gb}GB"),
        ("experimental", "autoMemoryReclaim", "gradual"),
        ("experimental", "sparseVhd", "true"),
    ]


def plan_wslconfig_fixes(path: Path | None = None) -> WslConfigPlan | None:
    """Plan the missing `.wslconfig` defaults, keeping every key the user already set (Windows only)."""
    if sys.platform != "win32":
        return None
    target = path if path is not None else wslconfig_path()
    original: str | None = None
    if target.exists():
        try:
            original = target.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            return WslConfigPlan(target, None, "", error=f"Cannot read {target} as UTF-8 text: {exc}")

    text = original or ""
    newline = "\r\n" if original is None or "\r\n" in original else "\n"
    lines = text.splitlines(keepends=True)
    insert_after: dict[str, int] = {}
    existing: dict[str, tuple[str, str]] = {}
    current = ""
    for index, line in enumerate(lines):
        stripped = line.lstrip("\ufeff").strip()
        if header := _WSL_SECTION_RE.fullmatch(stripped):
            current = header.group(1).lower()
            insert_after[current] = index
        elif current and (pair := _WSL_KEY_RE.fullmatch(stripped)):
            existing.setdefault(pair.group(1).lower(), (current, pair.group(2)))
            insert_after[current] = index

    added: list[tuple[str, str, str]] = []
    kept: list[tuple[str, str, str]] = []
    for section, key, value in wslconfig_defaults(_total_memory_bytes()):
        if key.lower() in existing:
            kept.append((existing[key.lower()][0], key, existing[key.lower()][1]))
        else:
            added.append((section, key, value))

    new_sections: dict[str, list[str]] = {}
    for section, key, value in added:
        new_sections.setdefault(section, []).append(f"{key}={value}{newline}")
    for section in sorted((s for s in new_sections if s in insert_after), key=insert_after.get, reverse=True):
        index = insert_after[section]
        if not lines[index].endswith(("\n", "\r")):
            lines[index] += newline
        lines[index + 1 : index + 1] = new_sections[section]
    for section, entries in new_sections.items():
        if section in insert_after:
            continue
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += newline
        lines.extend(([newline] if lines else []) + [f"[{section}]{newline}", *entries])

    return WslConfigPlan(target, original, "".join(lines), added=added, kept=kept)


def save_backup(
    *,
    user_path: str | None,
    reg_type: int | None,
    git_prev: dict[str, str | None],
    backup_dir: Path = BACKUP_DIR,
    wslconfig: WslConfigPlan | None = None,
) -> Path:
    """Write a timestamped JSON backup before mutating registry, Git config or `.wslconfig`."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = backup_dir / f"backup-{stamp}.json"
    payload = {
        "created_at": stamp,
        "user_path": user_path,
        "user_path_reg_type": reg_type,
        "git_prev": git_prev,
    }
    if wslconfig is not None:
        # `content` is None when the file did not exist, so a restore deletes the created file.
        payload["wslconfig"] = {"path": str(wslconfig.path), "content": wslconfig.original}
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out


def apply_fixes(
    *,
    dry_run: bool = True,
    fix_path: bool = True,
    fix_git: bool = True,
    fix_wslconfig: bool = False,
    backup_dir: Path = BACKUP_DIR,
) -> FixSummary:
    """Preview or apply safe PATH, Git and (opt-in) `.wslconfig` Windows fixes."""
    path_plan: PathFixPlan | None = None
    reg_type: int | None = None
    if fix_path:
        current = read_user_path()
        if current is not None:
            raw_path, reg_type = current
            path_plan = clean_path_entries(raw_path)
            path_plan.reg_type_before = reg_type
            path_plan.reg_type_after = registry_type_for(path_plan.raw_after, reg_type)

    git_plan = plan_git_fixes() if fix_git else None
    wsl_plan = plan_wslconfig_fixes() if fix_wslconfig else None
    has_wsl = bool(wsl_plan and wsl_plan.has_changes)

    has_any = bool((path_plan and path_plan.has_changes) or (git_plan and git_plan.has_changes) or has_wsl)
    if dry_run or not has_any:
        return FixSummary(path_plan=path_plan, git_plan=git_plan, wslconfig_plan=wsl_plan, applied=False)

    git_prev = {k: old for k, (old, _) in (git_plan.changes.items() if git_plan else {})}
    backup_file = save_backup(
        user_path=path_plan.raw_before if (path_plan and path_plan.has_changes) else None,
        reg_type=reg_type,
        git_prev=git_prev,
        backup_dir=backup_dir,
        wslconfig=wsl_plan if has_wsl else None,
    )

    if path_plan and path_plan.has_changes:
        write_user_path(path_plan.raw_after, reg_type)

    if git_plan and git_plan.has_changes:
        for key, (_, new_val) in git_plan.changes.items():
            _git_set(key, new_val)

    if wsl_plan and has_wsl:
        wsl_plan.path.write_bytes(wsl_plan.updated.encode("utf-8"))

    return FixSummary(
        path_plan=path_plan,
        git_plan=git_plan,
        wslconfig_plan=wsl_plan,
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

    wslconfig = data.get("wslconfig")
    if isinstance(wslconfig, dict) and wslconfig.get("path"):
        target = Path(wslconfig["path"])
        if wslconfig.get("content") is None:
            target.unlink(missing_ok=True)
        else:
            target.write_bytes(str(wslconfig["content"]).encode("utf-8"))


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
