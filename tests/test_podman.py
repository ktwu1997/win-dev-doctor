"""Tests for the Podman check."""

from __future__ import annotations

import subprocess

from win_dev_doctor.checks import podman
from win_dev_doctor.models import Status

VERSION = "podman version 5.3.1"
EXE = "C:\\Program Files\\RedHat\\Podman\\podman.exe"


class Proc:
    def __init__(self, stdout: str = "", returncode: int = 0) -> None:
        self.stdout = stdout
        self.stderr = ""
        self.returncode = returncode


def _installed(monkeypatch, machines, platform: str = "win32") -> None:
    monkeypatch.setattr(podman.sys, "platform", platform)
    monkeypatch.setattr(podman.shutil, "which", lambda binary: EXE)
    monkeypatch.setattr(podman, "_podman_version", lambda executable: VERSION)
    monkeypatch.setattr(podman, "_podman_machines", lambda executable: machines)


def test_missing_podman_is_information(monkeypatch) -> None:
    monkeypatch.setattr(podman.shutil, "which", lambda binary: None)

    result = podman.PodmanCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(podman.shutil, "which", lambda binary: EXE)
    monkeypatch.setattr(podman, "_podman_version", lambda executable: None)

    result = podman.PodmanCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary


def test_version_reads_first_output_line(monkeypatch) -> None:
    def run(args, **kwargs):
        assert args == [EXE, "--version"]
        assert kwargs["timeout"]
        return Proc(f"{VERSION}\n")

    monkeypatch.setattr(podman.subprocess, "run", run)

    assert podman._podman_version(EXE) == VERSION


def test_version_is_none_when_podman_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(podman.subprocess, "run", fail)

    assert podman._podman_version(EXE) is None


def test_running_machine_is_ok(monkeypatch) -> None:
    _installed(
        monkeypatch,
        [
            {"Name": "dev", "Default": False, "Running": False},
            {"Name": "podman-machine-default", "Default": True, "Running": True},
        ],
    )

    result = podman.PodmanCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary
    assert "podman-machine-default" in result.summary
    assert "running" in result.summary
    assert "dev: stopped" in result.details


def test_stopped_machine_warns(monkeypatch) -> None:
    _installed(monkeypatch, [{"Name": "podman-machine-default", "Default": True, "Running": False}])

    result = podman.PodmanCheck().run()

    assert result.status is Status.WARN
    assert "stopped" in result.summary
    assert "podman machine start" in result.fix_hint


def test_no_machine_warns(monkeypatch) -> None:
    _installed(monkeypatch, [])

    result = podman.PodmanCheck().run()

    assert result.status is Status.WARN
    assert "no Podman machine" in result.summary
    assert "podman machine init" in result.fix_hint


def test_unreadable_machine_list_warns(monkeypatch) -> None:
    _installed(monkeypatch, "`podman machine list` timed out")

    result = podman.PodmanCheck().run()

    assert result.status is Status.WARN
    assert "timed out" in result.summary


def test_linux_skips_machine_probe(monkeypatch) -> None:
    def no_probe(executable):
        raise AssertionError("podman machine list must not run on Linux")

    _installed(monkeypatch, None, platform="linux")
    monkeypatch.setattr(podman, "_podman_machines", no_probe)

    result = podman.PodmanCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary


def test_machine_list_parses_json(monkeypatch) -> None:
    def run(args, **kwargs):
        assert args == [EXE, "machine", "list", "--format", "json"]
        assert kwargs["timeout"]
        return Proc('[{"Name": "podman-machine-default", "Running": true}]')

    monkeypatch.setattr(podman.subprocess, "run", run)

    assert podman._podman_machines(EXE) == [{"Name": "podman-machine-default", "Running": True}]


def test_machine_list_empty(monkeypatch) -> None:
    monkeypatch.setattr(podman.subprocess, "run", lambda *args, **kwargs: Proc("[]\n"))

    assert podman._podman_machines(EXE) == []


def test_machine_list_bad_json(monkeypatch) -> None:
    monkeypatch.setattr(podman.subprocess, "run", lambda *args, **kwargs: Proc("not json"))

    assert "invalid JSON" in podman._podman_machines(EXE)


def test_machine_list_non_list_json(monkeypatch) -> None:
    monkeypatch.setattr(podman.subprocess, "run", lambda *args, **kwargs: Proc('{"Name": "x"}'))

    assert "invalid JSON" in podman._podman_machines(EXE)


def test_machine_list_timeout(monkeypatch) -> None:
    def slow(args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(podman.subprocess, "run", slow)

    assert "timed out" in podman._podman_machines(EXE)


def test_machine_list_nonzero_exit(monkeypatch) -> None:
    monkeypatch.setattr(podman.subprocess, "run", lambda *args, **kwargs: Proc("", returncode=125))

    assert "failed" in podman._podman_machines(EXE)


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "podman" in {check.id for check in discover_checks()}
