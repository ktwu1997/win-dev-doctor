"""Tests for inspecting the active Ruby toolchain."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import dev_tools, ruby_env
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_missing_ruby_skips_version_probes(monkeypatch) -> None:
    monkeypatch.setattr(ruby_env.shutil, "which", {"gem": "C:/ruby/gem.cmd"}.get)
    monkeypatch.setattr(
        dev_tools.subprocess, "run", lambda *args, **kwargs: pytest.fail("unexpected process")
    )
    assert ruby_env.RubyEnvCheck().run().status is Status.INFO


@pytest.mark.parametrize("have_bundler", [True, False])
def test_reports_tool_versions_and_optional_bundler(monkeypatch, have_bundler) -> None:
    paths = {"ruby": "C:/ruby/ruby.exe", "gem": "C:/ruby/gem.cmd"}
    if have_bundler:
        paths["bundle"] = "C:/ruby/bundle.cmd"
    monkeypatch.setattr(ruby_env.shutil, "which", paths.get)
    versions = {
        "C:/ruby/ruby.exe": "ruby 3.4.2",
        "C:/ruby/gem.cmd": "3.6.2",
        "C:/ruby/bundle.cmd": "Bundler 2.6.2",
    }

    def run(args, **kwargs):
        assert args[1:] == ["--version"]
        return subprocess.CompletedProcess(args, 0, stdout=versions[args[0]], stderr="")

    monkeypatch.setattr(dev_tools.subprocess, "run", run)
    result = ruby_env.RubyEnvCheck().run()
    assert result.status is Status.OK
    assert result.details == [
        "ruby: ruby 3.4.2",
        "gem: 3.6.2",
        "bundle: Bundler 2.6.2" if have_bundler else "bundle: not on PATH",
    ]


def test_unreadable_ruby_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(ruby_env.shutil, "which", {"ruby": "C:/ruby/ruby.exe"}.get)
    monkeypatch.setattr(ruby_env, "_probe_tool", lambda *args: None)
    result = ruby_env.RubyEnvCheck().run()
    assert result.status is Status.WARN
    assert "ruby" in result.summary


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["ruby-env"])] == ["ruby-env"]
