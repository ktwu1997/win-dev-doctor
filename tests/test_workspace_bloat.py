"""Check workspace scan and cleanup using small disposable directory trees."""

from __future__ import annotations

import json
import os
import time

import pytest
from typer.testing import CliRunner

from win_dev_doctor.cli import app
from win_dev_doctor.workspace_bloat import remove_workspace_cache, scan_workspace


def _folder(root, relative, size):
    directory = root / relative
    directory.mkdir(parents=True)
    (directory / "file").write_bytes(b"a" * size)
    return directory


def test_scan_never_lists_folders_inside_a_matched_target(tmp_path) -> None:
    big = _folder(tmp_path, "a/node_modules", 5)
    _folder(big, "nested/node_modules", 3)
    small = _folder(tmp_path, "b/.venv", 4)
    _folder(tmp_path, ".git/objects/target", 20)
    assert [(item.path, item.size_bytes) for item in scan_workspace(tmp_path)] == [(big, 8), (small, 4)]


def test_age_filter_uses_latest_file_change(tmp_path) -> None:
    stale = _folder(tmp_path, "a/target", 4)
    fresh = _folder(tmp_path, "b/target", 5)
    old = time.time() - 40 * 86400
    for item in (stale, stale / "file", fresh):
        os.utime(item, (old, old))
    assert [item.path for item in scan_workspace(tmp_path, older_than=30)] == [stale]


def test_scan_lists_additional_build_and_cache_names(tmp_path) -> None:
    names = {"venv", "build", ".gradle", "__pycache__"}
    for name in names | {"src"}:
        _folder(tmp_path, name, 1)
    assert {item.path.name for item in scan_workspace(tmp_path)} == names


def test_changed_candidate_is_preserved(tmp_path) -> None:
    directory = _folder(tmp_path, "target", 1)
    (cache,) = scan_workspace(tmp_path)
    (directory / "more").write_bytes(b"new contents")
    with pytest.raises(ValueError, match="changed"):
        remove_workspace_cache(tmp_path, cache)
    assert directory.is_dir()


def test_app_previews_by_default_and_removes_with_yes(tmp_path) -> None:
    directory = _folder(tmp_path, "node_modules", 5)
    unrelated = _folder(tmp_path, "source", 1)
    runner = CliRunner()
    preview = runner.invoke(app, ["bloat", str(tmp_path), "--json", "--dry-run", "--yes"])
    assert preview.exit_code == 0
    assert json.loads(preview.output)[0]["status"] == "preview"
    assert directory.exists()
    applied = runner.invoke(app, ["bloat", str(tmp_path), "--json", "--yes"])
    assert applied.exit_code == 0
    assert json.loads(applied.output)[0]["status"] == "removed"
    assert not directory.exists()
    assert unrelated.exists()
