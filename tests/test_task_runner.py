"""Test the Taskfile and Taskwarrior diagnostics with both binaries."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import task_runner, taskwarrior
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


@pytest.mark.parametrize(
    "output, task_status, taskwarrior_status",
    [
        ("Task version: v3.55.0", Status.OK, Status.INFO),
        ("3.4.1", Status.INFO, Status.OK),
        ("", Status.WARN, Status.WARN),
    ],
)
def test_shared_executable_name(monkeypatch, output, task_status, taskwarrior_status) -> None:
    path = "C:/Tools/task.exe"
    monkeypatch.setattr(task_runner.shutil, "which", lambda tool: path)

    def run(args, **kwargs):
        assert args in ([path, "--version"], ["task", "--version"])
        return subprocess.CompletedProcess(args, 0, stdout=output, stderr="")

    monkeypatch.setattr(subprocess, "run", run)
    assert task_runner.TaskRunnerCheck().run().status is task_status
    assert taskwarrior.TaskwarriorCheck().run().status is taskwarrior_status


def test_missing_task_runner_is_informational(monkeypatch) -> None:
    monkeypatch.setattr(task_runner.shutil, "which", lambda tool: None)
    assert task_runner.TaskRunnerCheck().run().status is Status.INFO


def test_task_runner_is_discovered() -> None:
    assert [check.id for check in discover_checks(["task-runner"])] == ["task-runner"]
