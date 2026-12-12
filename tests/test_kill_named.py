"""Test process-name selection and confirmation with mock process handles."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from win_dev_doctor.checks import ports
from win_dev_doctor.cli import app


def test_matches_exact_windows_executable_and_excludes_current_process(monkeypatch) -> None:
    monkeypatch.setattr(ports.sys, "platform", "win32")
    monkeypatch.setattr(ports.os, "getpid", lambda: 100)
    processes = [
        SimpleNamespace(pid=100, info={"name": "node.exe", "create_time": 20.0}),
        SimpleNamespace(pid=201, info={"name": "NODE.EXE", "create_time": 10.0}),
        SimpleNamespace(pid=202, info={"name": "node-helper.exe", "create_time": 12.0}),
    ]
    monkeypatch.setattr(ports.psutil, "process_iter", lambda attrs: processes)
    assert ports.list_named_processes("node") == [ports.NamedProcess(201, "NODE.EXE", 10.0)]


def test_stop_skips_pid_reused_after_preview(monkeypatch) -> None:
    process = SimpleNamespace(create_time=lambda: 12.0, terminate=lambda: pytest.fail("reused PID"))
    monkeypatch.setattr(ports.psutil, "Process", lambda pid: process)
    stopped, errors = ports.stop_named_processes([ports.NamedProcess(9001, "node.exe", 10.0)])
    assert stopped == []
    assert errors == ["PID 9001 changed since preview"]


def test_cli_previews_and_respects_confirmation(monkeypatch) -> None:
    match = ports.NamedProcess(9001, "node.exe", 10.0)
    monkeypatch.setattr("win_dev_doctor.cli.list_named_processes", lambda name: [match])
    calls = []

    def stop(matches, *, force):
        calls.append((matches, force))
        return matches, []

    monkeypatch.setattr("win_dev_doctor.cli.stop_named_processes", stop)
    runner = CliRunner()
    preview = runner.invoke(app, ["kill", "--name", "node", "--dry-run", "--yes"])
    assert preview.exit_code == 0 and "Would stop node.exe (PID 9001)" in preview.output
    declined = runner.invoke(app, ["kill", "--name", "node"], input="n\n")
    assert declined.exit_code == 0 and "Aborted" in declined.output
    assert not calls
    applied = runner.invoke(app, ["kill", "--name", "node", "--yes", "--force"])
    assert applied.exit_code == 0
    assert calls == [([match], True)]
