"""Tests for the 127.0.0.1 loopback socket round-trip check."""

from __future__ import annotations

from win_dev_doctor.checks import loopback
from win_dev_doctor.checks.loopback import LoopbackCheck, LoopbackProbe, probe_loopback
from win_dev_doctor.models import Status


class _FakeSocket:
    """Minimal stand-in for `socket.socket` used to simulate loopback failures."""

    def __init__(self, plan: dict[str, object], registry: list[_FakeSocket]) -> None:
        self.plan = plan
        self.closed = False
        self.timeout: float | None = None
        self.peer: _FakeSocket | None = None
        self.inbox = bytearray()
        registry.append(self)
        self.registry = registry

    def _maybe_raise(self, key: str) -> None:
        exc = self.plan.get(key)
        if isinstance(exc, BaseException):
            raise exc

    def settimeout(self, value: float) -> None:
        self.timeout = value

    def bind(self, address: tuple[str, int]) -> None:
        self._maybe_raise("bind")

    def listen(self, backlog: int) -> None:
        self._maybe_raise("listen")

    def getsockname(self) -> tuple[str, int]:
        return ("127.0.0.1", 50123)

    def connect(self, address: tuple[str, int]) -> None:
        self._maybe_raise("connect")

    def accept(self) -> tuple[_FakeSocket, tuple[str, int]]:
        self._maybe_raise("accept")
        conn = _FakeSocket(self.plan, self.registry)
        client = self.registry[1]
        conn.peer, client.peer = client, conn
        return conn, ("127.0.0.1", 50124)

    def sendall(self, data: bytes) -> None:
        self._maybe_raise("sendall")
        assert self.peer is not None
        tamper = self.plan.get("tamper")
        self.peer.inbox.extend(tamper if isinstance(tamper, bytes) else data)

    def recv(self, size: int) -> bytes:
        chunk = bytes(self.inbox[:size])
        del self.inbox[:size]
        return chunk

    def close(self) -> None:
        self.closed = True


def _patch_socket(monkeypatch, plan: dict[str, object]) -> list[_FakeSocket]:
    created: list[_FakeSocket] = []
    monkeypatch.setattr(loopback.socket, "socket", lambda *args, **kwargs: _FakeSocket(plan, created))
    return created


def test_probe_succeeds_with_fake_sockets_and_closes_everything(monkeypatch) -> None:
    created = _patch_socket(monkeypatch, {})
    probe = probe_loopback(timeout=0.5)
    assert probe.ok
    assert probe.port == 50123
    assert created and all(s.closed for s in created)
    assert all(s.timeout == 0.5 for s in created)


def test_probe_reports_bind_failure(monkeypatch) -> None:
    created = _patch_socket(monkeypatch, {"bind": PermissionError(13, "Permission denied")})
    probe = probe_loopback()
    assert not probe.ok
    assert probe.stage == "bind"
    assert "Permission denied" in probe.error
    assert all(s.closed for s in created)


def test_probe_reports_connection_refused(monkeypatch) -> None:
    created = _patch_socket(monkeypatch, {"connect": ConnectionRefusedError(10061, "refused")})
    probe = probe_loopback()
    assert not probe.ok
    assert probe.stage == "connect"
    assert "refused" in probe.error
    assert len(created) == 2 and all(s.closed for s in created)


def test_probe_reports_connect_timeout(monkeypatch) -> None:
    created = _patch_socket(monkeypatch, {"connect": TimeoutError("timed out")})
    probe = probe_loopback()
    assert not probe.ok
    assert probe.stage == "connect"
    assert "timed out" in probe.error
    assert all(s.closed for s in created)


def test_probe_reports_accept_timeout_as_connect_stage(monkeypatch) -> None:
    created = _patch_socket(monkeypatch, {"accept": TimeoutError("timed out")})
    probe = probe_loopback()
    assert not probe.ok
    assert probe.stage == "connect"
    assert all(s.closed for s in created)


def test_probe_reports_data_mismatch(monkeypatch) -> None:
    created = _patch_socket(monkeypatch, {"tamper": b"garbled-bytes-here!"})
    probe = probe_loopback()
    assert not probe.ok
    assert probe.stage == "exchange"
    assert "mismatch" in probe.error
    assert all(s.closed for s in created)


def test_probe_reports_send_error(monkeypatch) -> None:
    created = _patch_socket(monkeypatch, {"sendall": ConnectionResetError(10054, "reset by peer")})
    probe = probe_loopback()
    assert not probe.ok
    assert probe.stage == "exchange"
    assert "reset" in probe.error
    assert all(s.closed for s in created)


def test_check_ok_when_probe_succeeds(monkeypatch) -> None:
    monkeypatch.setattr(loopback, "probe_loopback", lambda: LoopbackProbe(ok=True, port=50123))
    result = LoopbackCheck().run()
    assert result.check_id == "loopback"
    assert result.status == Status.OK
    assert "127.0.0.1" in result.summary
    assert result.fix_hint is None


def test_check_fails_with_hint_when_probe_fails(monkeypatch) -> None:
    monkeypatch.setattr(
        loopback,
        "probe_loopback",
        lambda: LoopbackProbe(ok=False, stage="connect", error="ConnectionRefusedError: refused"),
    )
    result = LoopbackCheck().run()
    assert result.status == Status.FAIL
    assert "connect" in result.summary
    assert any("refused" in line for line in result.details)
    assert result.fix_hint


def test_real_loopback_round_trip() -> None:
    probe = probe_loopback(timeout=2.0)
    assert probe.ok, probe.error
    assert probe.port and probe.port > 0
