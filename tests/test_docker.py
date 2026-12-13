"""Mocked checks for Docker client and engine availability."""

from __future__ import annotations

import pytest

from win_dev_doctor.checks import dev_tools, docker
from win_dev_doctor.models import Status
from win_dev_doctor.proc_timeout import BoundedResult
from win_dev_doctor.registry import discover_checks


def test_no_client_is_informational(monkeypatch) -> None:
    monkeypatch.setattr(docker.shutil, "which", lambda command: None)
    monkeypatch.setattr(dev_tools, "run_bounded", lambda *a, **kw: pytest.fail("unexpected process"))
    assert docker.DockerCheck().run().status is Status.INFO


@pytest.mark.parametrize(
    ("returncode", "output", "status"),
    [
        (0, "28.0.4\n", Status.OK),
        (0, "<no value>\n", Status.WARN),
        (1, "", Status.WARN),
    ],
)
def test_requires_a_server_version(monkeypatch, returncode, output, status) -> None:
    executable = "C:/Docker/docker.exe"
    monkeypatch.setattr(docker.shutil, "which", {"docker": executable}.get)
    monkeypatch.setattr(dev_tools.shutil, "which", {"docker": executable}.get)

    def run(cmd, *, timeout, encoding="utf-8"):
        assert cmd == [executable, "version", "--format", "{{.Server.Version}}"]
        assert timeout == 3
        return BoundedResult(output, "", returncode)

    monkeypatch.setattr(dev_tools, "run_bounded", run)
    result = docker.DockerCheck().run()
    assert result.status is status
    if status is Status.OK:
        assert "28.0.4" in result.summary


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["docker"])] == ["docker"]
