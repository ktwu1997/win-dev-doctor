"""Verify a TCP round trip over 127.0.0.1 works for local dev servers."""

from __future__ import annotations

import contextlib
import socket
from dataclasses import dataclass

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_LOOPBACK_HOST = "127.0.0.1"
_PAYLOAD = b"win-dev-doctor-loopback"


@dataclass(frozen=True, slots=True)
class LoopbackProbe:
    """Outcome of a single loopback bind/connect/exchange probe."""

    ok: bool
    stage: str = ""
    error: str = ""
    port: int | None = None


def _describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


def _recv_exact(sock: socket.socket, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            break
        data.extend(chunk)
    return bytes(data)


def probe_loopback(timeout: float = 2.0) -> LoopbackProbe:
    """Bind an ephemeral 127.0.0.1 port, connect to it and echo a few bytes back."""
    sockets: list[socket.socket] = []
    stage = "bind"
    port: int | None = None
    try:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sockets.append(server)
        server.settimeout(timeout)
        server.bind((_LOOPBACK_HOST, 0))
        server.listen(1)
        port = server.getsockname()[1]

        stage = "connect"
        client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sockets.append(client)
        client.settimeout(timeout)
        client.connect((_LOOPBACK_HOST, port))
        conn, _ = server.accept()
        sockets.append(conn)
        conn.settimeout(timeout)

        stage = "exchange"
        client.sendall(_PAYLOAD)
        received = _recv_exact(conn, len(_PAYLOAD))
        conn.sendall(received)
        echoed = _recv_exact(client, len(_PAYLOAD))
        if received != _PAYLOAD or echoed != _PAYLOAD:
            return LoopbackProbe(
                ok=False,
                stage=stage,
                error=f"data mismatch: sent {len(_PAYLOAD)} bytes, echoed {echoed!r}",
                port=port,
            )
    except OSError as exc:
        return LoopbackProbe(ok=False, stage=stage, error=_describe(exc), port=port)
    finally:
        for sock in reversed(sockets):
            with contextlib.suppress(OSError):
                sock.close()
    return LoopbackProbe(ok=True, port=port)


_FIX_HINTS = {
    "bind": (
        "Binding to 127.0.0.1 failed: check that IPv4 is enabled and that no security software "
        "or policy restricts opening local sockets."
    ),
    "connect": (
        "Connecting to a local listener failed: check firewall or endpoint security software that "
        "filters loopback traffic, and any LSP/VPN client hooking the network stack."
    ),
    "exchange": (
        "Loopback data did not round-trip: check endpoint security, VPN or traffic-inspection "
        "software that intercepts local TCP connections."
    ),
}


class LoopbackCheck(BaseCheck):
    id = "loopback"
    name = "Loopback Sockets"
    category = "runtime"
    description = "Bind, connect and exchange bytes over 127.0.0.1 to confirm local TCP loopback works."
    order = 63

    def run(self) -> CheckResult:
        probe = probe_loopback()
        if probe.ok:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.OK,
                summary=f"TCP round trip over {_LOOPBACK_HOST} works",
                details=[f"Bound, connected and echoed {len(_PAYLOAD)} bytes on port {probe.port}"],
            )

        details = [f"Loopback {probe.stage} failed: {probe.error}"]
        if probe.port is not None:
            details.append(f"Ephemeral port used: {probe.port}")
        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.FAIL,
            summary=f"{_LOOPBACK_HOST} loopback {probe.stage} failed",
            details=details,
            fix_hint=_FIX_HINTS.get(probe.stage),
        )
