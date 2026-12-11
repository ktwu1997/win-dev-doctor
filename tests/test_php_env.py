"""Tests for the PHP and optional Composer check."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import dev_tools, php_env
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_missing_php_skips_version_commands(monkeypatch) -> None:
    monkeypatch.setattr(php_env.shutil, "which", {"composer": "C:/tools/composer.bat"}.get)
    monkeypatch.setattr(dev_tools.subprocess, "run", lambda *a, **kw: pytest.fail("unexpected process"))
    assert php_env.PhpEnvCheck().run().status is Status.INFO


@pytest.mark.parametrize("has_composer", [True, False])
def test_reports_php_and_optional_composer(monkeypatch, has_composer) -> None:
    versions = {"C:/php/php.exe": "PHP 8.4.0", "C:/tools/composer.bat": "Composer version 2.8.0"}
    paths = {"php": "C:/php/php.exe"}
    if has_composer:
        paths["composer"] = "C:/tools/composer.bat"
    monkeypatch.setattr(php_env.shutil, "which", paths.get)

    def run(args, **kwargs):
        assert args[1:] == ["--version"]
        return subprocess.CompletedProcess(args, 0, stdout=versions[args[0]], stderr="")

    monkeypatch.setattr(dev_tools.subprocess, "run", run)
    result = php_env.PhpEnvCheck().run()
    assert result.status is Status.OK
    assert result.details == [
        "PHP 8.4.0",
        "Composer version 2.8.0" if has_composer else "Composer is not on PATH",
    ]


def test_unreadable_php_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(php_env.shutil, "which", {"php": "C:/php/php.exe"}.get)
    monkeypatch.setattr(php_env, "_probe_tool", lambda *args: None)
    assert php_env.PhpEnvCheck().run().status is Status.WARN


def test_check_is_discovered() -> None:
    assert [check.id for check in discover_checks(["php-env"])] == ["php-env"]
