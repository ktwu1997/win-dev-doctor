"""`wdd fix` must never expand `%VARIABLES%` out of PATH, and must store them expandably."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from win_dev_doctor import fixer

needs_windows = pytest.mark.skipif(
    sys.platform != "win32", reason="HKCU\\Environment\\Path handling is Windows-only"
)


class _FakeKey:
    def __init__(self, store: FakeWinreg) -> None:
        self.store = store

    def __enter__(self) -> _FakeKey:
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False


class FakeWinreg:
    """Stand-in for the registry so tests never touch the real HKCU\\Environment key."""

    HKEY_CURRENT_USER = "HKCU"
    KEY_READ = 1
    KEY_SET_VALUE = 2
    REG_SZ = 1
    REG_EXPAND_SZ = 2

    def __init__(self, value: str = "", reg_type: int = 2) -> None:
        self.value: tuple[str, int] = (value, reg_type)
        self.history: list[tuple[str, int, str]] = []

    def OpenKey(self, hive: str, subkey: str, reserved: int = 0, access: int = 0) -> _FakeKey:
        return _FakeKey(self)

    def SetValueEx(self, key: _FakeKey, name: str, reserved: int, reg_type: int, value: str) -> None:
        self.history.append((name, reg_type, value))
        self.value = (value, reg_type)

    def QueryValueEx(self, key: _FakeKey, name: str) -> tuple[str, int]:
        return self.value


def test_clean_path_entries_keeps_expandable_entries_verbatim(monkeypatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    (home / "tools").mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    entry = "%USERPROFILE%" + os.sep + "tools"
    missing = str(tmp_path / "gone")

    plan = fixer.clean_path_entries(os.pathsep.join([entry, missing]))

    assert plan.raw_after == entry
    assert "%USERPROFILE%" in plan.raw_after
    assert plan.removed_missing == [missing]
    assert plan.kept_unresolved == []


def test_clean_path_entries_keeps_variables_it_cannot_resolve(monkeypatch) -> None:
    monkeypatch.delenv("WDD_UNSET_VAR", raising=False)
    entry = "%WDD_UNSET_VAR%" + os.sep + "bin"

    plan = fixer.clean_path_entries(entry)

    assert plan.raw_after == entry
    assert plan.kept_unresolved == [entry]
    assert plan.removed_missing == []
    assert plan.has_changes is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows %VAR% expansion")
def test_clean_path_entries_dedupes_variable_and_literal_forms(monkeypatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    (home / "tools").mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    entry = "%USERPROFILE%" + os.sep + "tools"

    plan = fixer.clean_path_entries(os.pathsep.join([entry, str(home / "tools")]))

    assert plan.raw_after == entry
    assert plan.removed_duplicates == [str(home / "tools")]


@pytest.mark.parametrize(
    ("value", "declared", "expected"),
    [
        ("%USERPROFILE%\\bin", fixer.REG_SZ, fixer.REG_EXPAND_SZ),
        ("%USERPROFILE%\\bin", fixer.REG_EXPAND_SZ, fixer.REG_EXPAND_SZ),
        ("C:\\tools", fixer.REG_SZ, fixer.REG_SZ),
        ("C:\\tools", fixer.REG_EXPAND_SZ, fixer.REG_EXPAND_SZ),
        ("C:\\tools", None, fixer.REG_EXPAND_SZ),
    ],
)
def test_registry_type_for(value: str, declared: int | None, expected: int) -> None:
    assert fixer.registry_type_for(value, declared) == expected


@needs_windows
def test_write_user_path_escalates_a_reg_sz_value_holding_variables(monkeypatch) -> None:
    fake = FakeWinreg("C:\\old", fixer.REG_SZ)
    monkeypatch.setitem(sys.modules, "winreg", fake)

    fixer.write_user_path("%USERPROFILE%\\bin", fixer.REG_SZ)

    assert fake.value == ("%USERPROFILE%\\bin", fixer.REG_EXPAND_SZ)


@needs_windows
def test_write_user_path_keeps_a_reg_sz_value_without_variables(monkeypatch) -> None:
    fake = FakeWinreg("C:\\old", fixer.REG_EXPAND_SZ)
    monkeypatch.setitem(sys.modules, "winreg", fake)

    fixer.write_user_path("C:\\tools", fixer.REG_SZ)

    assert fake.value == ("C:\\tools", fixer.REG_SZ)


@needs_windows
def test_write_user_path_rejects_a_registry_that_does_not_round_trip(monkeypatch) -> None:
    fake = FakeWinreg()
    fake.QueryValueEx = lambda key, name: ("something else", fixer.REG_SZ)  # type: ignore[method-assign]
    monkeypatch.setitem(sys.modules, "winreg", fake)

    with pytest.raises(RuntimeError, match="did not round-trip"):
        fixer.write_user_path("C:\\tools", fixer.REG_SZ)


@needs_windows
def test_apply_fixes_repairs_a_reg_sz_path_and_backup_keeps_the_original_type(
    monkeypatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    (home / "tools").mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    original = "%USERPROFILE%" + os.sep + "tools"
    fake = FakeWinreg(original, fixer.REG_SZ)
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.setattr(fixer, "plan_git_fixes", lambda: fixer.GitFixPlan())

    backup_dir = tmp_path / "backups"
    summary = fixer.apply_fixes(dry_run=False, backup_dir=backup_dir)

    assert summary.applied is True
    assert summary.path_plan is not None and summary.path_plan.type_change is True
    assert fake.value == (original, fixer.REG_EXPAND_SZ)
    payload = json.loads((summary.backup_file or Path()).read_text(encoding="utf-8"))
    assert payload["user_path"] == original
    assert payload["user_path_reg_type"] == fixer.REG_SZ


@needs_windows
def test_rollback_restores_the_path_text(monkeypatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    (home / "tools").mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    entry = "%USERPROFILE%" + os.sep + "tools"
    original = os.pathsep.join([entry, str(tmp_path / "gone")])
    fake = FakeWinreg(original, fixer.REG_EXPAND_SZ)
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.setattr(fixer, "plan_git_fixes", lambda: fixer.GitFixPlan())

    backup_dir = tmp_path / "backups"
    summary = fixer.apply_fixes(dry_run=False, backup_dir=backup_dir)
    assert fake.value == (entry, fixer.REG_EXPAND_SZ)
    assert summary.backup_file is not None

    fixer.rollback_last_fix(backup_dir=backup_dir)

    assert fake.value == (original, fixer.REG_EXPAND_SZ)


@needs_windows
def test_apply_fixes_dry_run_reports_the_type_repair_only(monkeypatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    (home / "tools").mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    original = "%USERPROFILE%" + os.sep + "tools"
    fake = FakeWinreg(original, fixer.REG_SZ)
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.setattr(fixer, "plan_git_fixes", lambda: fixer.GitFixPlan())

    summary = fixer.apply_fixes(dry_run=True, backup_dir=tmp_path / "backups")

    assert summary.applied is False
    assert summary.path_plan is not None and summary.path_plan.has_changes is True
    assert summary.path_plan.removed_missing == []
    assert fake.history == []
