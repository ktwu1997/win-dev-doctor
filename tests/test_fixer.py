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
