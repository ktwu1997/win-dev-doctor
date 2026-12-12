"""Tests for the Poetry toolchain check."""

from __future__ import annotations

import subprocess

from win_dev_doctor.checks import dev_tools
from win_dev_doctor.checks.poetry_tool import PoetryCheck
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_poetry_missing_is_informational(monkeypatch) -> None:
    monkeypatch.setattr(dev_tools.shutil, "which", lambda binary: None)

    result = PoetryCheck().run()

    assert result.status is Status.INFO


def test_poetry_reports_version(monkeypatch) -> None:
    monkeypatch.setattr(dev_tools.shutil, "which", lambda binary: f"/usr/bin/{binary}")

    def run(command, **kwargs):
        assert kwargs["timeout"] == 3
        if command == ["poetry", "--version"]:
            return subprocess.CompletedProcess(command, 0, "Poetry (version 2.2.0)\n", "")
        assert command in (["poetry", "config", "cache-dir"], ["poetry", "config", "virtualenvs.path"])
        return subprocess.CompletedProcess(command, 1, "", "Unavailable")

    monkeypatch.setattr(dev_tools.subprocess, "run", run)

    result = PoetryCheck().run()

    assert result.status is Status.OK
    assert result.summary == "Poetry (version 2.2.0)"
    assert result.details == []


def test_poetry_measures_configured_cache_and_virtualenvs(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(dev_tools.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    cache = tmp_path / "custom poetry cache"
    virtualenvs = cache / "environments"
    virtualenvs.mkdir(parents=True)
    (cache / "package.txt").write_bytes(b"abc")
    (virtualenvs / "metadata.txt").write_bytes(b"12345")
    output = {
        "--version": "Poetry (version 2.2.0)",
        "cache-dir": str(cache),
        "virtualenvs.path": "{cache-dir}/environments",
    }

    def run(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, f"{output[command[-1]]}\n", "")

    monkeypatch.setattr(dev_tools.subprocess, "run", run)
    result = PoetryCheck().run()
    assert result.status is Status.OK
    assert result.details == ["Cache: 8 B", "Virtualenvs: 5 B"]


def test_poetry_check_is_discovered() -> None:
    assert "poetry" in {check.id for check in discover_checks()}
