"""Resolve user dot-files when the Windows profile or Documents folder is redirected.

OneDrive Known Folder Move can point Documents at ``%USERPROFILE%\\OneDrive\\Documents``
and some managed setups leave ``HOME`` pointing at a profile that no longer exists.
Git and ``ssh`` then disagree with the files the user actually edits, so every lookup
goes through this module instead of a bare ``Path.home()``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path


def _is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _declared_homes(env: Mapping[str, str]) -> list[Path]:
    """Home candidates in the order Windows tools consider them."""
    candidates: list[Path] = []
    if home := env.get("HOME"):
        candidates.append(Path(home))
    if profile := env.get("USERPROFILE"):
        candidates.append(Path(profile))
    drive, tail = env.get("HOMEDRIVE"), env.get("HOMEPATH")
    if drive and tail:
        candidates.append(Path(f"{drive}{tail}"))
    return candidates


def user_home(env: Mapping[str, str] | None = None) -> Path:
    """Return the first declared home that exists, else the first declaration."""
    source = os.environ if env is None else env
    candidates = _declared_homes(source)
    for candidate in candidates:
        if _is_dir(candidate):
            return candidate
    if candidates:
        return candidates[0]
    return Path.home()


def _registry_documents() -> Path | None:
    """Read the Documents known-folder target from the registry (redirect-aware)."""
    if os.name != "nt":
        return None
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "Personal")
    except (OSError, ValueError):
        return None
    expanded = os.path.expandvars(str(value)) if value else ""
    return Path(expanded) if expanded else None


def documents_dirs(env: Mapping[str, str] | None = None) -> list[Path]:
    """Every place a redirected Documents folder may live, existing ones first."""
    source = os.environ if env is None else env
    candidates: list[Path] = []
    registry = _registry_documents()
    if registry is not None:
        candidates.append(registry)
    for key in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        if base := source.get(key):
            candidates.append(Path(base) / "Documents")
    candidates.append(user_home(source) / "Documents")

    seen: set[str] = set()
    existing: list[Path] = []
    for candidate in candidates:
        key = os.path.normcase(os.path.abspath(candidate))
        if key in seen:
            continue
        seen.add(key)
        if _is_dir(candidate):
            existing.append(candidate)
    return existing


def user_roots(env: Mapping[str, str] | None = None) -> list[Path]:
    """Roots to search for dot-files: the real home, then redirected Documents folders."""
    return [user_home(env), *documents_dirs(env)]


def find_user_path(name: str, *, env: Mapping[str, str] | None = None) -> Path:
    """Return the first existing ``<root>/<name>``, or ``<home>/<name>`` when none exists."""
    for root in user_roots(env):
        candidate = root / name
        if os.path.lexists(candidate):
            return candidate
    return user_home(env) / name


def git_environment(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Copy the environment with ``HOME``/``USERPROFILE`` repaired when they point nowhere.

    Git resolves ``--global`` today through ``HOME`` first, so a stale value makes
    ``~/.gitconfig`` unreachable even though the file exists elsewhere.
    """
    copied = dict(os.environ if env is None else env)
    home = user_home(copied)
    for key in ("HOME", "USERPROFILE"):
        current = copied.get(key)
        if key in copied and current and _is_dir(Path(current)):
            continue
        copied[key] = str(home)
    return copied
