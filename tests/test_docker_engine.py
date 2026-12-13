"""Stopped Docker Desktop must surface as a bounded timeout, not a hang or a silent skip."""

from __future__ import annotations

import sys
import time

from win_dev_doctor import proc_timeout
from win_dev_doctor.checks import dev_tools, docker
from win_dev_doctor.docker_ports import list_docker_bindings
from win_dev_doctor.models import Status

PYTHON = sys.executable
FAST = 1.2


def _fake_docker(monkeypatch) -> None:
    monkeypatch.setattr(docker.shutil, "which", lambda binary: PYTHON)
    monkeypatch.setattr(dev_tools.shutil, "which", lambda binary: PYTHON)


def test_probe_tool_reports_missing(monkeypatch) -> None:
    monkeypatch.setattr(dev_tools.shutil, "which", lambda binary: None)
    probe = dev_tools.probe_tool("docker", ["docker", "--version"])
    assert probe.version is None
    assert probe.reason == dev_tools.PROBE_REASON_MISSING


def test_probe_tool_bounded_kills_a_child_that_keeps_the_pipe_open(monkeypatch) -> None:
    monkeypatch.setattr(dev_tools.shutil, "which", lambda binary: PYTHON)
    # Same shape as a stopped Docker Desktop: the CLI exits, its helper keeps stdout open.
    script = (
        "import subprocess, sys; "
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)']); "
        "print('24.0.7')"
    )
    start = time.monotonic()
    probe = dev_tools.probe_tool_bounded("docker", [PYTHON, "-c", script], timeout=0.5)
    elapsed = time.monotonic() - start
    assert probe.version is None
    assert probe.reason == dev_tools.PROBE_REASON_TIMEOUT
    assert elapsed < 5, elapsed


def test_probe_tool_still_classifies_a_plain_run_timeout(monkeypatch) -> None:
    monkeypatch.setattr(dev_tools.shutil, "which", lambda binary: PYTHON)

    def run(*args, **kwargs):
        raise dev_tools.subprocess.TimeoutExpired(cmd=args[0], timeout=kwargs.get("timeout", 3))

    monkeypatch.setattr(dev_tools.subprocess, "run", run)
    probe = dev_tools.probe_tool("docker", [PYTHON, "-c", "pass"], timeout=1.0)
    assert probe.reason == dev_tools.PROBE_REASON_TIMEOUT


def test_probe_tool_reports_error_for_nonzero_exit(monkeypatch) -> None:
    monkeypatch.setattr(dev_tools.shutil, "which", lambda binary: PYTHON)
    probe = dev_tools.probe_tool(
        "docker",
        [
            PYTHON,
            "-c",
            "import sys; sys.stderr.write('error during connect'); sys.exit(1)",
        ],
    )
    assert probe.version is None
    assert probe.reason == dev_tools.PROBE_REASON_ERROR


def test_probe_tool_returns_first_line(monkeypatch) -> None:
    monkeypatch.setattr(dev_tools.shutil, "which", lambda binary: PYTHON)
    probe = dev_tools.probe_tool("docker", [PYTHON, "-c", "print('24.0.7'); print('noise')"])
    assert probe.version == "24.0.7"
    assert probe.reason == dev_tools.PROBE_REASON_OK


def test_docker_check_timeout_points_at_docker_desktop(monkeypatch) -> None:
    _fake_docker(monkeypatch)
    monkeypatch.setattr(
        docker,
        "probe_tool_bounded",
        lambda *args, **kwargs: dev_tools.ToolProbe(None, dev_tools.PROBE_REASON_TIMEOUT),
    )
    result = docker.DockerCheck().run()
    assert result.status is Status.WARN
    assert "did not answer within" in result.summary
    assert "Docker Desktop" in (result.fix_hint or "")


def test_docker_check_unreachable_engine_keeps_old_wording(monkeypatch) -> None:
    _fake_docker(monkeypatch)
    monkeypatch.setattr(
        docker,
        "probe_tool_bounded",
        lambda *args, **kwargs: dev_tools.ToolProbe(None, dev_tools.PROBE_REASON_ERROR),
    )
    result = docker.DockerCheck().run()
    assert result.status is Status.WARN
    assert result.summary == "Docker CLI found, but its engine did not respond"


def test_docker_check_reachable(monkeypatch) -> None:
    _fake_docker(monkeypatch)
    monkeypatch.setattr(
        docker,
        "probe_tool_bounded",
        lambda *args, **kwargs: dev_tools.ToolProbe("27.3.1", dev_tools.PROBE_REASON_OK),
    )
    result = docker.DockerCheck().run()
    assert result.status is Status.OK
    assert "27.3.1" in result.summary


def test_run_bounded_returns_output_and_code() -> None:
    result = proc_timeout.run_bounded([PYTHON, "-c", "print('hello')"], timeout=FAST)
    assert result.ok
    assert result.stdout.strip() == "hello"


def test_run_bounded_reports_timeout_quickly() -> None:
    start = time.monotonic()
    result = proc_timeout.run_bounded([PYTHON, "-c", "import time; time.sleep(8)"], timeout=FAST)
    assert result.timed_out
    assert result.returncode is None
    assert time.monotonic() - start < 6


def test_list_docker_bindings_skips_second_call_after_timeout(monkeypatch) -> None:
    calls: list[list[str]] = []
    timeouts: list[float] = []

    def fake_run(cmd, *, timeout, encoding="utf-8"):
        calls.append(list(cmd))
        timeouts.append(timeout)
        return proc_timeout.BoundedResult("", "", None, timed_out=True)

    monkeypatch.setattr("win_dev_doctor.docker_ports.shutil.which", lambda program: "docker.exe")
    monkeypatch.setattr("win_dev_doctor.docker_ports.run_bounded", fake_run)
    monkeypatch.delenv("DOCKER_HOST", raising=False)
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    assert list_docker_bindings() == []
    assert len(calls) == 1
    assert calls[0][1:3] == ["context", "inspect"]
    assert timeouts == [3.0]


def test_list_docker_bindings_uses_timeout_constant(monkeypatch) -> None:
    seen: list[float] = []

    def fake_run(cmd, *, timeout, encoding="utf-8"):
        seen.append(timeout)
        return proc_timeout.BoundedResult("", "", 0)

    monkeypatch.setattr("win_dev_doctor.docker_ports.shutil.which", lambda program: "docker.exe")
    monkeypatch.setattr("win_dev_doctor.docker_ports.run_bounded", fake_run)
    monkeypatch.delenv("DOCKER_HOST", raising=False)
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    list_docker_bindings()
    # An empty host short-circuits before `docker ps`, so exactly one probe runs.
    assert seen == [3.0]
