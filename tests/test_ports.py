"""Tests for listening TCP port detection."""

from __future__ import annotations

import os
import socket
from types import SimpleNamespace

import psutil

from win_dev_doctor.checks import ports
from win_dev_doctor.checks.ports import list_listening_ports


def test_list_listening_ports_detects_local_socket() -> None:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    try:
        matches = list_listening_ports(port_filter=port)
        assert len(matches) >= 1
        assert any(m.port == port for m in matches)
    finally:
        srv.close()


def test_global_access_denied_falls_back_to_current_process(monkeypatch) -> None:
    def denied(*, kind):
        raise psutil.AccessDenied()

    conn = SimpleNamespace(
        status=psutil.CONN_LISTEN,
        laddr=SimpleNamespace(ip="127.0.0.1", port=45678),
        pid=os.getpid(),
    )
    monkeypatch.setattr(psutil, "net_connections", denied)
    monkeypatch.setattr(ports, "_own_process_connections", lambda: [conn])
    monkeypatch.setattr(ports, "_describe_pid", lambda pid: ("test", "", "", ""))

    entries = ports.list_listening_ports(port_filter=45678)

    assert len(entries) == 1
    assert entries[0].pid == os.getpid()
    assert entries[0].port == 45678
