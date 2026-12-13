"""PATH entries that hold spaces: parsing, lookup, and the CLI's in-process repair."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from win_dev_doctor import cli, path_snapshot, tool_lookup
from win_dev_doctor.checks.path_health import inspect_path

IS_WINDOWS = sys.platform == "win32"


def _real_ruff() -> str:
    ruff = shutil.which("ruff")
    if ruff:
        return ruff
    for folder in (Path(sys.executable).parent, Path(sys.executable).parent / "bin"):
        for suffix in ("", ".exe"):
            candidate = folder / f"ruff{suffix}"
            if candidate.is_file():
                return str(candidate)
    pytest.skip("ruff is not installed in this environment")


def _copy_ruff_into(folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("ruff.exe" if IS_WINDOWS else "ruff")
    shutil.copy2(_real_ruff(), target)
    if not IS_WINDOWS:
        target.chmod(0o755)
    return str(target)


@pytest.fixture
def spaced_ruff(tmp_path: Path) -> str:
    """A real executable inside a directory with spaces, like `C:\\Program Files\\...`."""
    return _copy_ruff_into(tmp_path / "Program Files" / "Ruff Tools")


def test_split_path_entries_keeps_spaced_entries_intact(tmp_path: Path) -> None:
    quoted = tmp_path / "Program Files" / "Git" / "cmd"
    padded = tmp_path / "Program Files" / "nodejs"
    raw = os.pathsep.join([f'"{quoted}"', f"  {padded}  ", "", '""'])

    assert tool_lookup.split_path_entries(raw) == [str(quoted), str(padded)]


def test_split_path_entries_respects_an_explicit_separator() -> None:
    assert tool_lookup.split_path_entries('"C:\\A B";C:\\C', ";") == ["C:\\A B", "C:\\C"]


def test_which_tool_finds_an_executable_in_a_spaced_folder(spaced_ruff: str) -> None:
    env = {"PATH": str(Path(spaced_ruff).parent), "PATHEXT": os.environ.get("PATHEXT", ".COM;.EXE")}

    assert tool_lookup.which_tool("ruff", env) == spaced_ruff


def test_which_tool_tolerates_a_quoted_spaced_folder(spaced_ruff: str) -> None:
    env = {"PATH": f'"{Path(spaced_ruff).parent}"', "PATHEXT": os.environ.get("PATHEXT", ".COM;.EXE")}

    assert tool_lookup.which_tool("ruff", env) == spaced_ruff


def test_which_tool_misses_when_the_folder_is_not_on_path(spaced_ruff: str, tmp_path: Path) -> None:
    env = {"PATH": str(tmp_path / "elsewhere")}

    assert tool_lookup.which_tool("nonexistent-spaced-tool", env) is None


def test_which_tool_accepts_an_explicit_path_with_spaces(spaced_ruff: str) -> None:
    assert tool_lookup.which_tool(spaced_ruff) == spaced_ruff
    assert tool_lookup.which_tool(str(Path(spaced_ruff).parent / "missing-tool")) is None


def test_which_tool_expands_variables_in_path(monkeypatch, spaced_ruff: str) -> None:
    monkeypatch.setenv("WDD_SPACED_ROOT", str(Path(spaced_ruff).parent))

    assert tool_lookup.which_tool("ruff", {"PATH": "%WDD_SPACED_ROOT%"}) == spaced_ruff


def test_normalize_process_path_strips_quotes_only(monkeypatch, tmp_path: Path) -> None:
    plain = str(tmp_path / "Program Files" / "Git" / "cmd")
    env = {"PATH": f'"{plain}"{os.pathsep}{tmp_path}'}

    changed = tool_lookup.normalize_process_path(env)

    assert changed == [f'"{plain}"']
    assert '"' not in env["PATH"]
    assert env["PATH"].startswith(plain)


def test_normalize_process_path_is_a_noop_without_quotes(monkeypatch) -> None:
    raw = os.pathsep.join([r"C:\Windows", r"C:\Program Files\nodejs"])
    env = {"PATH": raw}

    assert tool_lookup.normalize_process_path(env) == []
    assert env["PATH"] == raw


def test_inspect_path_handles_a_quoted_spaced_folder(monkeypatch, tmp_path: Path) -> None:
    spaced = tmp_path / "Program Files" / "Git" / "cmd"
    spaced.mkdir(parents=True)

    report = inspect_path(f'"{spaced}"' + os.pathsep + str(tmp_path / "gone"))

    assert report.entries == [str(spaced), str(tmp_path / "gone")]
    assert report.missing == [str(tmp_path / "gone")]
    assert report.duplicates == []


def test_path_snapshot_keeps_spaced_registry_entries(monkeypatch, tmp_path: Path) -> None:
    class Key:
        def __enter__(self) -> Key:
            return self

        def __exit__(self, *_exc: object) -> bool:
            return False

    values = {
        r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment": (
            r'C:\Windows;"C:\Program Files\Git\cmd"'
        ),
        "Environment": r'"C:\Program Files\nodejs";C:\Tools',
    }
    calls: list[str] = []

    class Winreg:
        HKEY_LOCAL_MACHINE = "HKLM"
        HKEY_CURRENT_USER = "HKCU"

        def OpenKey(self, hive: str, subkey: str) -> Key:
            calls.append(subkey)
            return Key()

        @staticmethod
        def QueryValueEx(key: Key, name: str) -> tuple[str, int]:
            return values[calls[-1]], 1

    monkeypatch.setattr(path_snapshot.sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "winreg", Winreg())

    snapshot = path_snapshot.collect_path_snapshot()

    assert snapshot["system"] == [r"C:\Windows", r"C:\Program Files\Git\cmd"]
    assert snapshot["user"] == [r"C:\Program Files\nodejs", r"C:\Tools"]


def test_cli_normalizes_a_quoted_path_and_reports_ruff(
    monkeypatch, spaced_ruff: str, tmp_path: Path
) -> None:
    spaced = str(Path(spaced_ruff).parent)
    monkeypatch.setenv("PATH", f'"{spaced}"' + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setenv("HOME", str(tmp_path))

    result = CliRunner().invoke(cli.app, ["check", "--only", "ruff", "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    (entry,) = payload
    assert entry["status"] == "ok", payload
    assert entry["summary"].startswith("Ruff is installed")
