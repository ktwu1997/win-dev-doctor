"""Check JUnit XML export through the normal check command."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from win_dev_doctor.cli import app
from win_dev_doctor.models import CheckResult, Status

SUITE_ATTRIBUTES = {"name", "tests", "failures", "errors", "skipped", "time"}
CASE_ATTRIBUTES = {"classname", "name", "time"}


@pytest.fixture
def checks(monkeypatch):
    def discover(selected):
        return [
            SimpleNamespace(run=lambda: CheckResult("healthy", "Healthy", "runtime", Status.OK, "ready")),
            SimpleNamespace(run=lambda: CheckResult("note", "Note", "runtime", Status.INFO, "FYI")),
            SimpleNamespace(
                run=lambda: CheckResult(
                    "path", "PATH", "runtime", Status.WARN, "One path is missing",
                    ["C:\\gone"], "wdd path --fix",
                )
            ),
            SimpleNamespace(
                run=lambda: CheckResult("compiler", "Compiler", "toolchain", Status.FAIL, "Cannot run <cl>")
            ),
        ]

    monkeypatch.setattr("win_dev_doctor.cli.discover_checks", discover)


def _parse(output: str) -> ET.Element:
    root = ET.fromstring(output)
    assert root.tag == "testsuites"
    suites = root.findall("testsuite")
    assert len(suites) == 1
    suite = suites[0]
    assert set(suite.attrib) == SUITE_ATTRIBUTES
    cases = suite.findall("testcase")
    assert int(suite.get("tests")) == len(cases)
    assert int(suite.get("failures")) == len(suite.findall("testcase/failure"))
    assert int(suite.get("skipped")) == len(suite.findall("testcase/skipped"))
    assert suite.get("errors") == "0"
    assert float(suite.get("time")) >= 0
    for attr in ("tests", "failures", "errors", "skipped"):
        assert root.get(attr) == suite.get(attr)
    for case in cases:
        assert set(case.attrib) == CASE_ATTRIBUTES
        assert float(case.get("time")) >= 0
        assert len(case) <= 1
    return suite


def test_check_emits_junit_xml(checks) -> None:
    result = CliRunner().invoke(app, ["check", "--format", "junit"])
    assert result.exit_code == 0, result.output
    suite = _parse(result.output)
    assert suite.get("name") == "win-dev-doctor"
    assert (suite.get("tests"), suite.get("failures"), suite.get("skipped")) == ("4", "1", "1")

    cases = {case.get("name"): case for case in suite.findall("testcase")}
    assert list(cases) == ["healthy", "note", "path", "compiler"]
    assert cases["healthy"].get("classname") == "win-dev-doctor.runtime"
    assert len(cases["healthy"]) == 0
    assert len(cases["note"]) == 0

    skipped = cases["path"].find("skipped")
    assert skipped.get("message") == "One path is missing"
    assert skipped.text == "C:\\gone\nFix: wdd path --fix"

    failure = cases["compiler"].find("failure")
    assert cases["compiler"].get("classname") == "win-dev-doctor.toolchain"
    assert failure.get("message") == "Cannot run <cl>"
    assert failure.get("type") == "fail"


def test_junit_exit_code_follows_strict(monkeypatch) -> None:
    warning = CheckResult("path", "PATH", "runtime", Status.WARN, "w")
    checks = [SimpleNamespace(run=lambda: warning)]
    monkeypatch.setattr("win_dev_doctor.cli.discover_checks", lambda selected: checks)
    strict = CliRunner().invoke(app, ["check", "--format", "JUnit", "--strict"])
    assert strict.exit_code == 1
    assert _parse(strict.output).get("skipped") == "1"


def test_junit_escapes_special_and_control_characters(monkeypatch) -> None:
    raw = 'a & b "q" \'s\' <x>\nnext \x1b[31mred\x1b[0m\x00'
    clean = 'a & b "q" \'s\' <x>\nnext [31mred[0m'
    checks = [
        SimpleNamespace(run=lambda: CheckResult("warn", "Warn", "runtime", Status.WARN, raw, [raw], raw)),
        SimpleNamespace(run=lambda: CheckResult("fail", "Fail", "runtime", Status.FAIL, raw, [raw])),
    ]
    monkeypatch.setattr("win_dev_doctor.cli.discover_checks", lambda selected: checks)
    result = CliRunner().invoke(app, ["check", "--format", "junit"])
    assert result.exit_code == 0, result.output
    cases = {case.get("name"): case for case in _parse(result.output).findall("testcase")}

    skipped = cases["warn"].find("skipped")
    assert skipped.get("message") == clean
    assert skipped.text == f"{clean}\nFix: {clean}"
    failure = cases["fail"].find("failure")
    assert failure.get("message") == clean
    assert failure.text == clean


def test_junit_rejects_json() -> None:
    result = CliRunner().invoke(app, ["check", "--format", "junit", "--json"])
    assert result.exit_code == 2
    import re

    plain_output = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    assert "Choose either --json or --format junit." in plain_output
