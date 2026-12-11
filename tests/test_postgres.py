"""Tests for the PostgreSQL client diagnostic."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import dev_tools, postgres
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_psql_missing_is_informational(monkeypatch) -> None:
    monkeypatch.setattr(postgres.shutil, "which", lambda name: None)
    monkeypatch.setattr(dev_tools.subprocess, "run", lambda *a, **kw: pytest.fail("psql should not run"))
    assert postgres.PostgresCheck().run().status is Status.INFO


@pytest.mark.parametrize(
    "returncode, output, expected",
    [(0, "psql (PostgreSQL) 19.0\n", Status.OK), (1, "", Status.WARN), (0, "", Status.WARN)],
)
def test_psql_uses_the_resolved_client(monkeypatch, returncode, output, expected) -> None:
    path = r"C:\Program Files\PostgreSQL\19\bin\psql.exe"
    monkeypatch.setattr(postgres.shutil, "which", lambda name: path if name == "psql" else None)

    def run(args, **kwargs):
        assert args == [path, "--version"]
        assert kwargs["timeout"] == 3
        return subprocess.CompletedProcess(args, returncode, stdout=output, stderr="")

    monkeypatch.setattr(dev_tools.subprocess, "run", run)
    result = postgres.PostgresCheck().run()
    assert result.status is expected
    if expected is Status.OK:
        assert result.summary == output.strip()


def test_postgres_check_is_discovered() -> None:
    assert [check.id for check in discover_checks(["postgres"])] == ["postgres"]
