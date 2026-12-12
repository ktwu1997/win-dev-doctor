"""Tests for opt-in parallel execution of the health checks."""

from __future__ import annotations

import json
from threading import Event

from typer.testing import CliRunner

from win_dev_doctor.cli import app
from win_dev_doctor.models import BaseCheck, CheckResult, Status


def test_parallel_json_keeps_check_order_and_isolates_errors(monkeypatch) -> None:
    fast_finished = Event()

    class FirstCheck(BaseCheck):
        id = "first"
        name = "First"
        category = "test"

        def run(self) -> CheckResult:
            assert fast_finished.wait(timeout=5)
            return CheckResult(self.id, self.name, self.category, Status.OK, "first result")

    class BrokenCheck(BaseCheck):
        id = "broken"
        name = "Broken"
        category = "test"

        def run(self) -> CheckResult:
            raise RuntimeError("private process output")

    class LastCheck(BaseCheck):
        id = "last"
        name = "Last"
        category = "test"

        def run(self) -> CheckResult:
            fast_finished.set()
            return CheckResult(self.id, self.name, self.category, Status.OK, "last result")

    monkeypatch.setattr(
        "win_dev_doctor.cli.discover_checks", lambda selected: [FirstCheck(), BrokenCheck(), LastCheck()]
    )
    result = CliRunner().invoke(app, ["check", "--parallel", "--json", "--strict", "--benchmark"])
    assert result.exit_code == 1
    checks = json.loads(result.output)
    assert [check["id"] for check in checks] == ["first", "broken", "last"]
    assert [check["status"] for check in checks] == ["ok", "fail", "ok"]
    assert all(check["duration_ms"] >= 0 for check in checks)
    assert "RuntimeError" in checks[1]["summary"]
    assert "private process output" not in result.output
