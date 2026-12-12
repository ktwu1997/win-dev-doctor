"""Check Docker port parsing and opt-in enrichment without a Docker engine."""

from __future__ import annotations

import json
import subprocess
from ipaddress import ip_address

from typer.testing import CliRunner

from win_dev_doctor.checks.ports import PortEntry
from win_dev_doctor.cli import app
from win_dev_doctor.docker_ports import DockerBinding, containers_for_port, list_docker_bindings


def _entry(port, address="127.0.0.1"):
    return PortEntry(port, address, 543, "com.docker.backend.exe", "", "")


def test_reads_local_published_tcp_ports(monkeypatch) -> None:
    monkeypatch.delenv("DOCKER_HOST", raising=False)
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setattr("win_dev_doctor.docker_ports.shutil.which", lambda program: "docker.exe")

    def run(args, **options):
        if args[1] == "context":
            assert args == ["docker.exe", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"]
            return subprocess.CompletedProcess(args, 0, "npipe:////./pipe/docker_engine\n", "")
        assert args == ["docker.exe", "ps", "--format", "{{json .}}"]
        ports = "0.0.0.0:3000-3001->80-81/tcp, [::1]:4000->90/tcp, 999/udp, 0.0.0.0:3000->80/udp"
        return subprocess.CompletedProcess(args, 0, json.dumps({"Names": "sample-web", "Ports": ports}), "")

    monkeypatch.setattr("win_dev_doctor.docker_ports.subprocess.run", run)
    bindings = list_docker_bindings()
    assert containers_for_port(_entry(3001), bindings) == ["sample-web"]
    assert containers_for_port(_entry(3002), bindings) == []
    assert containers_for_port(_entry(4000, "::1"), bindings) == ["sample-web"]
    assert containers_for_port(_entry(4000), bindings) == []


def test_ignores_remote_context(monkeypatch) -> None:
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setenv("DOCKER_HOST", "ssh://example.invalid")
    monkeypatch.setattr("win_dev_doctor.docker_ports.shutil.which", lambda program: "docker.exe")

    def fail(*args, **options):
        raise AssertionError("remote daemon must not be queried for local sockets")

    monkeypatch.setattr("win_dev_doctor.docker_ports.subprocess.run", fail)
    assert list_docker_bindings() == []


def test_json_only_includes_container_names_when_requested(monkeypatch) -> None:
    monkeypatch.setattr("win_dev_doctor.cli.list_listening_ports", lambda **options: [_entry(3000)])
    calls = []

    def docker_bindings():
        calls.append(True)
        return [DockerBinding(ip_address("0.0.0.0"), 3000, 3000, "sample-web")]

    monkeypatch.setattr("win_dev_doctor.cli.list_docker_bindings", docker_bindings)
    runner = CliRunner()
    default = runner.invoke(app, ["ports", "--json"])
    assert default.exit_code == 0
    assert "docker_containers" not in json.loads(default.output)[0]
    assert not calls
    enriched = runner.invoke(app, ["ports", "--json", "--docker"])
    assert enriched.exit_code == 0
    assert json.loads(enriched.output)[0]["docker_containers"] == ["sample-web"]
    assert calls == [True]
