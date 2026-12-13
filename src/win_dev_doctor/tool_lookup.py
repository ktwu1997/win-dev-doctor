"""Path handling for tool lookups, including PATH entries that are quoted because they hold spaces."""

from __future__ import annotations

import os
import re
import shutil
import sys

_PERCENT_VAR = re.compile(r"%([^%]+)%")


def split_path_entries(raw: str, sep: str | None = None) -> list[str]:
    """Split a PATH string into entries: blanks dropped, surrounding quotes and padding removed.

    A folder with spaces stays one entry, whether it was stored as
    ``C:\\Program Files\\Git\\cmd`` or as the quoted ``"C:\\Program Files\\Git\\cmd"``.
    """
    separator = os.pathsep if sep is None else sep
    entries: list[str] = []
    for part in raw.split(separator):
        entry = part.strip().strip('"').strip()
        if entry:
            entries.append(entry)
    return entries


def _is_executable(path: str) -> bool:
    if not os.path.isfile(path):
        return False
    if sys.platform == "win32":
        return True
    return os.access(path, os.X_OK)


def _candidates(name: str) -> list[str]:
    if sys.platform != "win32" or os.path.splitext(name)[1]:
        return [name]
    extensions = [ext for ext in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if ext]
    return [name + ext.lower() for ext in extensions]


def _expand_entry(entry: str, env: dict[str, str] | None) -> str:
    """Expand `%NAME%` registry-style references from the environment, then the usual `$NAME` forms."""
    if _PERCENT_VAR.search(entry):
        source = {**os.environ, **(env or {})}

        def replace(match: re.Match[str]) -> str:
            return source.get(match.group(1), match.group(0))

        entry = _PERCENT_VAR.sub(replace, entry)
    return os.path.expandvars(entry)


def search_directories(env: dict[str, str] | None = None) -> list[str]:
    """Return the PATH folders usable for lookups: unquoted and with `%VARS%` expanded."""
    source = os.environ if env is None else env
    return [_expand_entry(entry, env) for entry in split_path_entries(source.get("PATH", ""))]


def which_tool(name: str, env: dict[str, str] | None = None) -> str | None:
    """Find an executable like `shutil.which`, but tolerant of quoted PATH folders.

    `shutil.which` (and `CreateProcess`) do not match a directory that is still
    wrapped in quotes, so a tool installed under `C:\\Program Files\\...` looks
    missing whenever the stored PATH entry kept its quotes. This resolver walks
    the PATH entries itself. With an explicit `env` it never consults the real
    process PATH, so a lookup can be tested against a synthetic one.
    """
    if not name:
        return None
    if os.path.dirname(name):
        expanded = _expand_entry(name, env)
        return expanded if _is_executable(expanded) else None
    for directory in search_directories(env):
        for candidate in _candidates(name):
            path = os.path.join(directory, candidate)
            if _is_executable(path):
                return path
    return shutil.which(name) if env is None else None


def normalize_process_path(env: dict[str, str] | None = None) -> list[str]:
    """Strip redundant quotes from this process's PATH and report the entries that changed.

    Windows accepts ``"C:\\Program Files\\X"`` as a stored PATH entry, but tool
    lookup and `CreateProcess` only match the unquoted folder, so the tool looks
    missing. Only the in-memory copy is tidied — the registry value is never
    touched — and nothing happens when no entry is quoted.
    """
    target = os.environ if env is None else env
    raw = target.get("PATH", "")
    if '"' not in raw:
        return []
    changed = [part for part in raw.split(os.pathsep) if part != part.strip().strip('"').strip()]
    target["PATH"] = os.pathsep.join(split_path_entries(raw))
    return changed
