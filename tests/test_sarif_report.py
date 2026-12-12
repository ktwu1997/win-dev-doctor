"""Check SARIF export through the normal check command."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from win_dev_doctor.cli import app
from win_dev_doctor.models import CheckResult, Status


@pytest.fixture
def checks(monkeypatch):
    def discover(selected):
        return [
            SimpleNamespace(run=lambda: CheckResult("healthy", "Healthy", "runtime", Status.OK, "ready")),
            SimpleNamespace(
                run=lambda: CheckResult("path", "PATH", "runtime", Status.WARN, "One path is missing")
            ),
            SimpleNamespace(
                run=lambda: CheckResult("compiler", "Compiler", "toolchain", Status.FAIL, "Cannot run")
            ),
        ]

    monkeypatch.setattr("win_dev_doctor.cli.discover_checks", discover)


def test_check_exports_only_actionable_findings(checks) -> None:
    result = CliRunner().invoke(app, ["check", "--format", "sarif", "--strict"])
    assert result.exit_code == 1
    document = json.loads(result.output)
    assert document["version"] == "2.1.0"
    run = document["runs"][0]
    assert run["tool"]["driver"]["name"] == "win-dev-doctor"
    assert [rule["id"] for rule in run["tool"]["driver"]["rules"]] == ["path", "compiler"]
    assert run["results"] == [
        {"ruleId": "path", "level": "warning", "message": {"text": "One path is missing"}},
        {"ruleId": "compiler", "level": "error", "message": {"text": "Cannot run"}},
    ]


def test_can_link_findings_to_a_workflow(checks, monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    workflow = tmp_path / ".github" / "workflows" / "dev checks.yml"
    workflow.parent.mkdir(parents=True)
    workflow.touch()
    result = CliRunner().invoke(
        app, ["check", "--format", "sarif", "--sarif-location", ".github/workflows/dev checks.yml"]
    )
    assert result.exit_code == 0, result.output
    finding = json.loads(result.output)["runs"][0]["results"][0]
    assert (
        finding["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        == ".github/workflows/dev%20checks.yml"
    )


@pytest.mark.parametrize(
    "flags",
    [
        ["--format", "text"],
        ["--format", "sarif", "--json"],
        ["--sarif-location", "check.yml"],
        ["--format", "sarif", "--sarif-location", "../check.yml"],
    ],
)
def test_invalid_sarif_flags_return_usage_error(flags) -> None:
    result = CliRunner().invoke(app, ["check", *flags])
    assert result.exit_code == 2
