"""Tests for safe PATH/Git fixing, backup creation, and rollback."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from win_dev_doctor import fixer


def test_clean_path_entries_removes_missing_and_duplicates(tmp_path: Path) -> None:
    dir_a = tmp_path / "tools"
    dir_b = tmp_path / "bin"
    missing = tmp_path / "gone"
    dir_a.mkdir()
    dir_b.mkdir()

    raw = os.pathsep.join([str(dir_a), str(missing), str(dir_b), str(dir_a)])
    plan = fixer.clean_path_entries(raw)

    assert plan.has_changes is True
    assert plan.removed_missing == [str(missing)]
    assert plan.removed_duplicates == [str(dir_a)]
    assert plan.raw_after == os.pathsep.join([str(dir_a), str(dir_b)])


def test_apply_fixes_dry_run_does_not_write(monkeypatch, tmp_path: Path) -> None:
    dir_a = tmp_path / "ok"
    dir_a.mkdir()
    missing = tmp_path / "missing"

    monkeypatch.setattr(fixer, "read_user_path", lambda: (f"{dir_a}{os.pathsep}{missing}", 2))
    monkeypatch.setattr(
        fixer,
        "plan_git_fixes",
        lambda: fixer.GitFixPlan(changes={"core.longpaths": (None, "true")}),
    )

    written: list[str] = []
    monkeypatch.setattr(fixer, "write_user_path", lambda val, _t=None: written.append(val))

    summary = fixer.apply_fixes(dry_run=True, backup_dir=tmp_path / "backups")
    assert summary.applied is False
    assert summary.backup_file is None
    assert written == []


def test_apply_fixes_and_rollback(monkeypatch, tmp_path: Path) -> None:
    dir_a = tmp_path / "ok"
    dir_a.mkdir()
    missing = tmp_path / "missing"
    original_path = f"{dir_a}{os.pathsep}{missing}"

    state = {"path": original_path, "git": {"core.longpaths": None}}

    monkeypatch.setattr(fixer, "read_user_path", lambda: (state["path"], 2))
    monkeypatch.setattr(
        fixer,
        "write_user_path",
        lambda val, _t=None: state.__setitem__("path", val),
    )
    monkeypatch.setattr(
        fixer,
        "plan_git_fixes",
        lambda: fixer.GitFixPlan(changes={"core.longpaths": (None, "true")}),
    )
    monkeypatch.setattr(fixer.shutil, "which", lambda _name: "git")
    monkeypatch.setattr(
        fixer,
        "_git_set",
        lambda k, v: state["git"].__setitem__(k, v),
    )

    backup_dir = tmp_path / "backups"
    summary = fixer.apply_fixes(dry_run=False, backup_dir=backup_dir)

    assert summary.applied is True
    assert summary.backup_file is not None and summary.backup_file.exists()
    assert state["path"] == str(dir_a)
    assert state["git"]["core.longpaths"] == "true"

    restored = fixer.rollback_last_fix(backup_dir=backup_dir)
    assert restored == summary.backup_file
    assert state["path"] == original_path
    assert state["git"]["core.longpaths"] is None


def _write_backup(backup_dir: Path, stamp: str, user_path: str) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    out = backup_dir / f"backup-{stamp}.json"
    out.write_text(
        json.dumps({"created_at": stamp, "user_path": user_path, "user_path_reg_type": 2, "git_prev": {}}),
        encoding="utf-8",
    )
    return out


def test_list_backups_newest_first(tmp_path: Path) -> None:
    backup_dir = tmp_path / "backups"
    _write_backup(backup_dir, "20261201T080000Z", "old")
    _write_backup(backup_dir, "20261210T093000Z", "new")
    (backup_dir / "notes.txt").write_text("ignored", encoding="utf-8")

    backups = fixer.list_backups(backup_dir=backup_dir)

    assert [b.name for b in backups] == ["backup-20261210T093000Z.json", "backup-20261201T080000Z.json"]
    assert backups[0].created_at == datetime(2026, 12, 10, 9, 30, tzinfo=timezone.utc)


def test_list_backups_empty_or_missing_dir(tmp_path: Path) -> None:
    assert fixer.list_backups(backup_dir=tmp_path / "missing") == []
    (tmp_path / "empty").mkdir()
    assert fixer.list_backups(backup_dir=tmp_path / "empty") == []


def test_restore_backup_by_name(monkeypatch, tmp_path: Path) -> None:
    backup_dir = tmp_path / "backups"
    older = _write_backup(backup_dir, "20261201T080000Z", "old-path")
    _write_backup(backup_dir, "20261210T093000Z", "new-path")
    written: list[str] = []
    monkeypatch.setattr(fixer, "write_user_path", lambda val, _t=None: written.append(val))

    restored = fixer.restore_backup(older.name, backup_dir=backup_dir)

    assert restored == older
    assert written == ["old-path"]


@pytest.mark.parametrize(
    "name",
    [
        "backup-20990101T000000Z.json",
        "../backup-20261201T080000Z.json",
        "sub/backup.json",
        "sub\\backup.json",
        "..",
    ],
)
def test_restore_backup_rejects_unknown_or_path_like_names(monkeypatch, tmp_path: Path, name: str) -> None:
    backup_dir = tmp_path / "backups"
    _write_backup(backup_dir, "20261201T080000Z", "old-path")
    _write_backup(tmp_path, "20261201T080000Z", "outside")
    written: list[str] = []
    monkeypatch.setattr(fixer, "write_user_path", lambda val, _t=None: written.append(val))

    with pytest.raises(ValueError):
        fixer.restore_backup(name, backup_dir=backup_dir)
    assert written == []


GIB = 1024**3


@pytest.fixture
def wsl_home(monkeypatch, tmp_path: Path) -> Path:
    """Pretend to run on Windows with USERPROFILE in tmp_path and 32 GB of RAM."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(fixer.sys, "platform", "win32")
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setattr(fixer, "_total_memory_bytes", lambda: 32 * GIB)
    return home


def test_wslconfig_plan_creates_file_with_documented_defaults(wsl_home: Path) -> None:
    plan = fixer.plan_wslconfig_fixes()

    assert plan is not None and plan.has_changes is True
    assert plan.path == wsl_home / ".wslconfig"
    assert plan.original is None
    assert plan.added == [
        ("wsl2", "memory", "8GB"),
        ("wsl2", "swap", "2GB"),
        ("experimental", "autoMemoryReclaim", "gradual"),
        ("experimental", "sparseVhd", "true"),
    ]
    assert plan.kept == []
    assert plan.updated == (
        "[wsl2]\r\nmemory=8GB\r\nswap=2GB\r\n\r\n[experimental]\r\nautoMemoryReclaim=gradual\r\nsparseVhd=true\r\n"
    )


@pytest.mark.parametrize(
    "total, memory, swap",
    [
        (int(1.5 * GIB), "1GB", "1GB"),
        (4 * GIB, "2GB", "1GB"),
        (6 * GIB, "3GB", "1GB"),
        (16 * GIB, "8GB", "2GB"),
        (64 * GIB, "8GB", "2GB"),
    ],
)
def test_wslconfig_memory_is_half_of_ram_capped_at_8gb(monkeypatch, wsl_home, total, memory, swap) -> None:
    monkeypatch.setattr(fixer, "_total_memory_bytes", lambda: total)

    plan = fixer.plan_wslconfig_fixes()

    assert plan is not None
    assert ("wsl2", "memory", memory) in plan.added
    assert ("wsl2", "swap", swap) in plan.added


def test_wslconfig_plan_keeps_user_values_comments_and_crlf(wsl_home: Path) -> None:
    original = (
        "# my settings\r\n"
        "[WSL2]\r\n"
        "Memory = 12GB  # big builds\r\n"
        "processors=4\r\n"
        "\r\n"
        "# network tweaks\r\n"
        "[network]\r\n"
        "foo=bar\r\n"
    )
    (wsl_home / ".wslconfig").write_bytes(original.encode("utf-8"))

    plan = fixer.plan_wslconfig_fixes()

    assert plan is not None and plan.original == original
    assert plan.kept == [("wsl2", "memory", "12GB  # big builds")]
    assert [key for _, key, _ in plan.added] == ["swap", "autoMemoryReclaim", "sparseVhd"]
    assert plan.updated == (
        "# my settings\r\n"
        "[WSL2]\r\n"
        "Memory = 12GB  # big builds\r\n"
        "processors=4\r\n"
        "swap=2GB\r\n"
        "\r\n"
        "# network tweaks\r\n"
        "[network]\r\n"
        "foo=bar\r\n"
        "\r\n"
        "[experimental]\r\n"
        "autoMemoryReclaim=gradual\r\n"
        "sparseVhd=true\r\n"
    )


def test_wslconfig_plan_adds_to_existing_experimental_section_with_lf(wsl_home: Path) -> None:
    original = "[experimental]\nsparseVhd=false\n[wsl2]\nswap=0"
    (wsl_home / ".wslconfig").write_text(original, encoding="utf-8", newline="")

    plan = fixer.plan_wslconfig_fixes()

    assert plan is not None
    assert plan.kept == [("wsl2", "swap", "0"), ("experimental", "sparseVhd", "false")]
    assert plan.updated == (
        "[experimental]\nsparseVhd=false\nautoMemoryReclaim=gradual\n[wsl2]\nswap=0\nmemory=8GB\n"
    )


def test_wslconfig_plan_keeps_key_set_in_another_section(wsl_home: Path) -> None:
    (wsl_home / ".wslconfig").write_text("[wsl2]\nautoMemoryReclaim=disabled\n", encoding="utf-8")

    plan = fixer.plan_wslconfig_fixes()

    assert plan is not None
    assert ("wsl2", "autoMemoryReclaim", "disabled") in plan.kept
    assert all(key != "autoMemoryReclaim" for _, key, _ in plan.added)


def test_wslconfig_plan_handles_utf8_bom(wsl_home: Path) -> None:
    original = "﻿[wsl2]\nmemory=6GB\n"
    (wsl_home / ".wslconfig").write_bytes(original.encode("utf-8"))

    plan = fixer.plan_wslconfig_fixes()

    assert plan is not None
    assert plan.kept == [("wsl2", "memory", "6GB")]
    assert plan.updated.startswith("﻿[wsl2]\nmemory=6GB\nswap=2GB\n")


def test_wslconfig_plan_refuses_non_utf8_file(wsl_home: Path) -> None:
    target = wsl_home / ".wslconfig"
    raw = "[wsl2]\nmemory=4GB\n".encode("utf-16")
    target.write_bytes(raw)

    plan = fixer.plan_wslconfig_fixes()
    assert plan is not None and plan.error and plan.has_changes is False

    summary = fixer.apply_fixes(
        dry_run=False, fix_path=False, fix_git=False, fix_wslconfig=True, backup_dir=wsl_home / "b"
    )
    assert summary.applied is False
    assert target.read_bytes() == raw


def test_wslconfig_is_windows_only(monkeypatch, wsl_home: Path) -> None:
    monkeypatch.setattr(fixer.sys, "platform", "linux")

    assert fixer.plan_wslconfig_fixes() is None
    summary = fixer.apply_fixes(
        dry_run=False, fix_path=False, fix_git=False, fix_wslconfig=True, backup_dir=wsl_home / "b"
    )
    assert summary.applied is False and summary.wslconfig_plan is None
    assert not (wsl_home / ".wslconfig").exists()


def test_wslconfig_dry_run_does_not_write(wsl_home: Path) -> None:
    summary = fixer.apply_fixes(
        dry_run=True, fix_path=False, fix_git=False, fix_wslconfig=True, backup_dir=wsl_home / "b"
    )

    assert summary.applied is False and summary.backup_file is None
    assert summary.wslconfig_plan is not None and summary.wslconfig_plan.has_changes
    assert not (wsl_home / ".wslconfig").exists()


def test_wslconfig_not_planned_unless_requested(wsl_home: Path) -> None:
    summary = fixer.apply_fixes(dry_run=False, fix_path=False, fix_git=False, backup_dir=wsl_home / "b")

    assert summary.wslconfig_plan is None and summary.applied is False
    assert not (wsl_home / ".wslconfig").exists()


def test_wslconfig_nothing_to_do_writes_no_backup(wsl_home: Path) -> None:
    original = "[wsl2]\nmemory=4GB\nswap=1GB\n[experimental]\nautoMemoryReclaim=dropCache\nsparseVhd=true\n"
    (wsl_home / ".wslconfig").write_text(original, encoding="utf-8")
    backup_dir = wsl_home / "b"

    summary = fixer.apply_fixes(
        dry_run=False, fix_path=False, fix_git=False, fix_wslconfig=True, backup_dir=backup_dir
    )

    assert summary.applied is False
    assert summary.wslconfig_plan is not None and len(summary.wslconfig_plan.kept) == 4
    assert not backup_dir.exists()
    assert (wsl_home / ".wslconfig").read_text(encoding="utf-8") == original


def test_wslconfig_apply_and_rollback_restores_previous_file(wsl_home: Path) -> None:
    target = wsl_home / ".wslconfig"
    original = "# keep me\r\n[wsl2]\r\nmemory=12GB\r\n"
    target.write_bytes(original.encode("utf-8"))
    backup_dir = wsl_home / "b"

    summary = fixer.apply_fixes(
        dry_run=False, fix_path=False, fix_git=False, fix_wslconfig=True, backup_dir=backup_dir
    )

    assert summary.applied is True and summary.backup_file is not None
    data = json.loads(summary.backup_file.read_text(encoding="utf-8"))
    assert data["wslconfig"] == {"path": str(target), "content": original}
    assert data["user_path"] is None and data["git_prev"] == {}
    written = target.read_bytes().decode("utf-8")
    assert written.startswith(original) and "memory=8GB" not in written
    assert "autoMemoryReclaim=gradual" in written

    assert fixer.rollback_last_fix(backup_dir=backup_dir) == summary.backup_file
    assert target.read_bytes() == original.encode("utf-8")


def test_wslconfig_rollback_removes_created_file(wsl_home: Path) -> None:
    target = wsl_home / ".wslconfig"
    backup_dir = wsl_home / "b"

    summary = fixer.apply_fixes(
        dry_run=False, fix_path=False, fix_git=False, fix_wslconfig=True, backup_dir=backup_dir
    )
    assert summary.applied is True and target.exists()
    assert json.loads(summary.backup_file.read_text(encoding="utf-8"))["wslconfig"]["content"] is None

    fixer.restore_backup(summary.backup_file.name, backup_dir=backup_dir)
    assert not target.exists()
    fixer.restore_backup(summary.backup_file.name, backup_dir=backup_dir)
    assert not target.exists()


def test_old_backup_without_wslconfig_leaves_wslconfig_alone(monkeypatch, wsl_home: Path) -> None:
    target = wsl_home / ".wslconfig"
    target.write_text("[wsl2]\nmemory=4GB\n", encoding="utf-8")
    backup_dir = wsl_home / "b"
    old = _write_backup(backup_dir, "20261201T080000Z", "old-path")
    written: list[str] = []
    monkeypatch.setattr(fixer, "write_user_path", lambda val, _t=None: written.append(val))

    fixer.restore_backup(old.name, backup_dir=backup_dir)

    assert written == ["old-path"]
    assert target.read_text(encoding="utf-8") == "[wsl2]\nmemory=4GB\n"
