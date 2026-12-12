"""Tests for the Scoop PATH lookup."""

from __future__ import annotations

import os

import pytest

from win_dev_doctor.checks import scoop
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


@pytest.fixture(autouse=True)
def _no_scoop_root(monkeypatch, tmp_path):
    monkeypatch.setenv("SCOOP", str(tmp_path / "no-scoop"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))


def _scoop_root(monkeypatch, tmp_path, *, on_path: bool):
    root = tmp_path / "scoop"
    shims = root / "shims"
    shims.mkdir(parents=True)
    monkeypatch.setenv("SCOOP", str(root))
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path / "bin"), *([str(shims)] if on_path else [])]))
    monkeypatch.setattr(scoop.shutil, "which", lambda name: str(shims / "scoop.cmd") if on_path else None)
    return root, shims


def _shim(shims, name: str, target) -> None:
    (shims / f"{name}.shim").write_text(f'path = "{target}"\nargs = --flag\n', encoding="utf-8")


@pytest.mark.parametrize(("path", "status"), [("C:/scoop/shims/scoop.cmd", Status.OK), (None, Status.INFO)])
def test_scoop_path(monkeypatch, path, status) -> None:
    def which(name):
        assert name == "scoop"
        return path

    monkeypatch.setattr(scoop.shutil, "which", which)
    assert scoop.ScoopCheck().run().status is status


def test_installed_but_shims_missing_from_path_warns(monkeypatch, tmp_path) -> None:
    _, shims = _scoop_root(monkeypatch, tmp_path, on_path=False)

    result = scoop.ScoopCheck().run()

    assert result.status is Status.WARN
    assert "not on PATH" in result.summary
    assert str(shims) in result.fix_hint


def test_default_root_in_home_is_detected(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    (home / "scoop" / "shims").mkdir(parents=True)
    monkeypatch.delenv("SCOOP")
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    monkeypatch.setattr(scoop.shutil, "which", lambda name: None)

    result = scoop.ScoopCheck().run()

    assert result.status is Status.WARN
    assert str(home / "scoop" / "shims") in result.fix_hint


def test_healthy_install_is_ok(monkeypatch, tmp_path) -> None:
    root, shims = _scoop_root(monkeypatch, tmp_path, on_path=True)
    target = root / "apps" / "git" / "current" / "bin" / "git.exe"
    target.parent.mkdir(parents=True)
    target.write_text("")
    _shim(shims, "git", target)
    (shims / "legacy.shim").write_text(f"path = {target}\n", encoding="utf-8")
    (shims / "empty.shim").write_text("args = --flag\n", encoding="utf-8")

    result = scoop.ScoopCheck().run()

    assert result.status is Status.OK
    assert result.summary == "Scoop is available on PATH"


def test_broken_shims_warn_and_are_listed(monkeypatch, tmp_path) -> None:
    root, shims = _scoop_root(monkeypatch, tmp_path, on_path=True)
    target = root / "apps" / "git" / "current" / "git.exe"
    target.parent.mkdir(parents=True)
    target.write_text("")
    _shim(shims, "git", target)
    missing = root / "apps" / "ripgrep" / "current" / "rg.exe"
    _shim(shims, "rg", missing)

    result = scoop.ScoopCheck().run()

    assert result.status is Status.WARN
    assert "1 Scoop shim " in result.summary
    assert result.details == [f"rg -> {missing}"]
    assert "scoop reset" in result.fix_hint


def test_broken_shim_list_is_capped(monkeypatch, tmp_path) -> None:
    root, shims = _scoop_root(monkeypatch, tmp_path, on_path=True)
    for index in range(15):
        _shim(shims, f"tool{index:02d}", root / "apps" / f"tool{index:02d}" / "tool.exe")

    result = scoop.ScoopCheck().run()

    assert result.status is Status.WARN
    assert "15 Scoop shims " in result.summary
    assert len(result.details) == 11
    assert result.details[0].startswith("tool00 -> ")
    assert result.details[-1] == "... and 5 more"


def test_missing_path_warning_also_lists_broken_shims(monkeypatch, tmp_path) -> None:
    root, shims = _scoop_root(monkeypatch, tmp_path, on_path=False)
    _shim(shims, "rg", root / "apps" / "ripgrep" / "current" / "rg.exe")

    result = scoop.ScoopCheck().run()

    assert result.status is Status.WARN
    assert "not on PATH" in result.summary
    assert any(line.startswith("rg -> ") for line in result.details)


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["scoop"])] == ["scoop"]
