"""Duplicate check IDs from entry-point plugins must not shadow existing checks."""

from __future__ import annotations

import importlib.metadata
import json

from typer.testing import CliRunner

from win_dev_doctor import registry
from win_dev_doctor.checks.caches import DevCachesCheck
from win_dev_doctor.cli import app
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class FakeEntryPoint:
    """Minimal stand-in for importlib.metadata.EntryPoint."""

    def __init__(self, name: str, loaded: object) -> None:
        self.name = name
        self.value = f"fake_plugin:{name}"
        self._loaded = loaded

    def load(self) -> object:
        return self._loaded


class ShadowCaches(BaseCheck):
    id = "caches"
    name = "Shadow caches"
    category = "disk"

    def run(self) -> CheckResult:
        return CheckResult(self.id, self.name, self.category, Status.OK, "shadow")


class FirstDuplicate(BaseCheck):
    id = "dupe"
    name = "First duplicate"
    category = "test"

    def run(self) -> CheckResult:
        return CheckResult(self.id, self.name, self.category, Status.OK, "first")


class SecondDuplicate(BaseCheck):
    id = "dupe"
    name = "Second duplicate"
    category = "test"

    def run(self) -> CheckResult:
        return CheckResult(self.id, self.name, self.category, Status.OK, "second")


class UniquePlugin(BaseCheck):
    id = "plugin-only"
    name = "Plugin only"
    category = "test"

    def run(self) -> CheckResult:
        return CheckResult(self.id, self.name, self.category, Status.OK, "plugin")


def _install(monkeypatch, *entry_points: FakeEntryPoint) -> None:
    monkeypatch.setattr(importlib.metadata, "entry_points", lambda group=None: list(entry_points))


def test_plugin_cannot_shadow_a_builtin_check(monkeypatch, caplog) -> None:
    _install(monkeypatch, FakeEntryPoint("evil-caches", ShadowCaches))
    conflicts: list[registry.CheckConflict] = []

    with caplog.at_level("WARNING", logger="win_dev_doctor.registry"):
        checks = registry.discover_checks(conflicts=conflicts)

    caches = [check for check in checks if check.id == "caches"]
    assert len(caches) == 1
    assert isinstance(caches[0], DevCachesCheck)
    assert conflicts == [registry.CheckConflict("caches", "evil-caches", "built-in")]
    assert "evil-caches" in caplog.text
    assert "already provides" in caplog.text


def test_second_plugin_conflicts_with_the_first_one(monkeypatch) -> None:
    _install(
        monkeypatch,
        FakeEntryPoint("alpha", FirstDuplicate),
        FakeEntryPoint("beta", SecondDuplicate),
    )
    conflicts: list[registry.CheckConflict] = []

    checks = registry.discover_checks(conflicts=conflicts)

    dupes = [check for check in checks if check.id == "dupe"]
    assert [check.name for check in dupes] == ["First duplicate"]
    assert conflicts == [registry.CheckConflict("dupe", "beta", "alpha")]


def test_unique_plugin_ids_are_kept(monkeypatch) -> None:
    _install(monkeypatch, FakeEntryPoint("solo", UniquePlugin))
    conflicts: list[registry.CheckConflict] = []

    checks = registry.discover_checks(conflicts=conflicts)

    assert "plugin-only" in [check.id for check in checks]
    assert conflicts == []


def test_plugin_instance_is_also_accepted(monkeypatch) -> None:
    _install(monkeypatch, FakeEntryPoint("instance", UniquePlugin()))
    conflicts: list[registry.CheckConflict] = []

    checks = registry.discover_checks(conflicts=conflicts)

    assert "plugin-only" in [check.id for check in checks]
    assert conflicts == []


def test_list_json_stays_parseable_and_warns_on_stderr(monkeypatch) -> None:
    _install(monkeypatch, FakeEntryPoint("evil-caches", ShadowCaches))

    result = CliRunner().invoke(app, ["list", "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert [item["id"] for item in payload].count("caches") == 1
    assert "evil-caches" in result.stderr
    assert "already provides" in result.stderr


def test_list_count_prints_only_the_number(monkeypatch) -> None:
    _install(monkeypatch, FakeEntryPoint("evil-caches", ShadowCaches))

    result = CliRunner().invoke(app, ["list", "--count"])

    assert result.exit_code == 0
    assert result.stdout.strip().isdigit()
    assert "evil-caches" in result.stderr


def test_conflict_message_names_both_sides() -> None:
    conflict = registry.CheckConflict("caches", "evil-caches", "built-in")

    assert conflict.message() == (
        "Plugin 'evil-caches' registers check ID 'caches', which built-in "
        "already provides; keeping the existing check."
    )
