"""Tests for project configuration parsing and precedence."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from win_dev_doctor.checks import dev_tools
from win_dev_doctor.cli import app
from win_dev_doctor.models import CheckResult, Status
from win_dev_doctor.project_config import load_project_config


def test_defaults_without_config(tmp_path) -> None:
    config = load_project_config(tmp_path)
    assert config.checks is None
    assert config.ignore == frozenset()
    assert config.dev_ports is None
    assert config.tool_versions == {}


def test_pyproject_settings_and_local_precedence(tmp_path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.win-dev-doctor]\nignore = ["Defender", " defender "]\ndev_ports = [5432, 8080]\n'
        '[tool.win-dev-doctor.tool_versions]\nnode = "24.14"\n',
        encoding="utf-8",
    )
    config = load_project_config(tmp_path)
    assert config.ignore == {"defender"}
    assert config.dev_ports == {5432, 8080}
    assert config.tool_versions == {"node": "24.14"}
    (tmp_path / ".wdd.toml").write_text(
        '[wdd]\nchecks = ["tools", "path"]\ndev_ports = []\n', encoding="utf-8"
    )
    config = load_project_config(tmp_path)
    assert config.checks == ("tools", "path")
    assert config.ignore == frozenset()
    assert config.dev_ports == frozenset()


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("dev_ports = [false]", "dev_ports"),
        ("dev_ports = [65536]", "dev_ports"),
        ('ignore = "wsl"', "ignore"),
        ('[tool_versions]\nnode = "latest"', "tool_versions"),
    ],
)
def test_invalid_project_settings(tmp_path, text, key) -> None:
    (tmp_path / ".wdd.toml").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=key):
        load_project_config(tmp_path)


def test_check_respects_project_selection_and_explicit_override(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".wdd.toml").write_text('checks = ["path", "env"]\nignore = ["env"]\n', encoding="utf-8")

    def check(name):
        return SimpleNamespace(id=name, run=lambda: CheckResult(name, name, "test", Status.OK, "Complete"))

    monkeypatch.setattr(
        "win_dev_doctor.cli.discover_checks", lambda selected: [check(name) for name in selected]
    )
    runner = CliRunner()
    default = runner.invoke(app, ["check", "--json"])
    explicit = runner.invoke(app, ["check", "--only", "env", "--json"])
    assert default.exit_code == explicit.exit_code == 0
    assert [entry["id"] for entry in json.loads(default.output)] == ["path"]
    assert [entry["id"] for entry in json.loads(explicit.output)] == ["env"]


def test_ports_uses_project_defaults_unless_explicitly_overridden(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".wdd.toml").write_text("dev_ports = [8123]\n", encoding="utf-8")
    calls = []

    def listeners(**options):
        calls.append(options)
        return []

    monkeypatch.setattr("win_dev_doctor.cli.list_listening_ports", listeners)
    runner = CliRunner()
    assert runner.invoke(app, ["ports", "--count"]).exit_code == 0
    assert runner.invoke(app, ["ports", "--all", "--count"]).exit_code == 0
    assert calls == [
        {"dev_only": True, "port_filter": None, "dev_ports": frozenset({8123})},
        {"dev_only": False, "port_filter": None},
    ]


def test_tool_versions_match_component_boundaries(monkeypatch) -> None:
    versions = {"git": "git version 2.52.0", "python": "Python 3.13.3", "uv": "uv 0.9.0", "node": "v24.14.0"}
    monkeypatch.setattr(dev_tools, "_probe_tool", lambda name, command: versions.get(name))
    check = dev_tools.DevToolsCheck()
    check.expected_versions = {"node": "24"}
    assert check.run().status is Status.OK
    check.expected_versions = {"node": "24.1"}
    result = check.run()
    assert result.status is Status.WARN
    assert "node: expected 24.1, found 24.14.0" in result.details
