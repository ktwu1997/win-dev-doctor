"""Snapshot persisted Windows PATH entries without changing the registry."""

from __future__ import annotations

import json
import sys
from difflib import unified_diff
from pathlib import Path

from win_dev_doctor.tool_lookup import split_path_entries


def collect_path_snapshot() -> dict[str, list[str]]:
    if sys.platform != "win32":
        raise ValueError("User and system PATH snapshots are only available on Windows.")
    import winreg

    snapshot = {}
    for scope, hive, subkey in (
        (
            "system",
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
        ),
        ("user", winreg.HKEY_CURRENT_USER, "Environment"),
    ):
        try:
            with winreg.OpenKey(hive, subkey) as key:
                raw, _ = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            raw = ""
        if not isinstance(raw, str):
            raise ValueError(f"The {scope} PATH registry value is not a string.")
        # Registry PATH values are semicolon-separated on Windows regardless of os.pathsep.
        snapshot[scope] = split_path_entries(raw, ";")
    return snapshot


def _lines(snapshot: dict[str, list[str]]) -> list[str]:
    if not isinstance(snapshot, dict) or set(snapshot) != {"system", "user"}:
        raise ValueError("Expected a snapshot with system and user PATH entries.")
    lines = ["Scope\tPATH entry"]
    for scope in ("system", "user"):
        entries = snapshot[scope]
        if not isinstance(entries, list) or not all(isinstance(entry, str) for entry in entries):
            raise ValueError(f"Expected a list of PATH entries for {scope}.")
        lines.extend(f"{scope}\t{entry}" for entry in entries)
    return lines


def _is_json(path: Path) -> bool:
    if path.suffix.lower() not in {".json", ".txt"}:
        raise ValueError("Use a .json or .txt file for the PATH snapshot.")
    return path.suffix.lower() == ".json"


def export_snapshot(path: Path, snapshot: dict[str, list[str]]) -> None:
    if _is_json(path):
        text = json.dumps(snapshot, ensure_ascii=False, indent=2)
    else:
        text = "\n".join(_lines(snapshot))
    path.write_text(text + "\n", encoding="utf-8")


def diff_snapshot(path: Path, snapshot: dict[str, list[str]]) -> str:
    as_json = _is_json(path)
    previous = path.read_text(encoding="utf-8-sig")
    before = _lines(json.loads(previous)) if as_json else previous.splitlines()
    if (
        not before
        or before[0] != "Scope\tPATH entry"
        or any(not line.startswith(("system\t", "user\t")) for line in before[1:])
    ):
        raise ValueError("Expected a text snapshot exported by wdd path.")
    changes = unified_diff(before, _lines(snapshot), fromfile=str(path), tofile="current PATH", lineterm="")
    return "\n".join(changes) or "No PATH changes."
