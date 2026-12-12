"""Map published TCP ports for a local Docker context."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address, ip_address

from win_dev_doctor.checks.ports import PortEntry

_TCP_BINDING = re.compile(r"(.+):(\d+)(?:-(\d+))?->\d+(?:-\d+)?/tcp")


@dataclass(frozen=True, slots=True)
class DockerBinding:
    address: IPv4Address | IPv6Address
    first_port: int
    last_port: int
    container: str


def _docker_output(executable: str, *arguments: str) -> str:
    try:
        proc = subprocess.run(
            [executable, *arguments],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout.strip()


def list_docker_bindings() -> list[DockerBinding]:
    executable = shutil.which("docker")
    if not executable:
        return []

    host = os.environ.get("DOCKER_HOST") if not os.environ.get("DOCKER_CONTEXT") else None
    if not host:
        host = _docker_output(executable, "context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    if not host.startswith(("unix://", "npipe:////./pipe/")):
        return []

    bindings = []
    for line in _docker_output(executable, "ps", "--format", "{{json .}}").splitlines():
        try:
            info = json.loads(line)
        except json.JSONDecodeError:
            continue
        if (
            not isinstance(info, dict)
            or not isinstance(info.get("Names"), str)
            or not isinstance(info.get("Ports"), str)
        ):
            continue

        for part in info["Ports"].split(","):
            match = _TCP_BINDING.fullmatch(part.strip())
            if not match:
                continue
            host, start, end = match.groups()
            try:
                address = ip_address(host.strip("[]"))
                first, last = int(start), int(end or start)
            except ValueError:
                continue
            if 0 < first <= last <= 65535:
                bindings.append(DockerBinding(address, first, last, info["Names"]))
    return bindings


def containers_for_port(entry: PortEntry, bindings: list[DockerBinding]) -> list[str]:
    try:
        address = ip_address(entry.address)
    except ValueError:
        return []
    return sorted(
        {
            binding.container
            for binding in bindings
            if binding.first_port <= entry.port <= binding.last_port
            and binding.address.version == address.version
            and (binding.address.is_unspecified or binding.address == address)
        }
    )
