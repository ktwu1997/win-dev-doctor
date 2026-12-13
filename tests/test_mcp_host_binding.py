"""Tests for the HTTP MCP bind address (--host) and its exposure warning."""

from __future__ import annotations

import re

import pytest
from typer.testing import CliRunner

from win_dev_doctor import mcp_server
from win_dev_doctor.cli import app

runner = CliRunner()

LOOPBACK = "127.0.0.1"

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def plain(text: str) -> str:
    """Drop Rich's colour codes so assertions survive a colour-capable terminal."""
    return _ANSI.sub("", text)


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.5", "localhost", "LOCALHOST", "::1"])
def test_loopback_hosts_are_recognised(host: str) -> None:
    assert mcp_server.is_loopback_host(host) is True


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "*", "192.168.1.10", "dev-box", "", "   "])
def test_non_loopback_hosts_are_rejected(host: str) -> None:
    assert mcp_server.is_loopback_host(host) is False


def test_http_transport_binds_loopback_by_default() -> None:
    assert mcp_server.serve_http.__defaults__ == (LOOPBACK, 8765)


def test_loopback_binding_produces_no_warning() -> None:
    assert mcp_server.exposure_warning(LOOPBACK, 8765) is None
    assert mcp_server.exposure_warning("localhost", 8765) is None


def test_wildcard_binding_warns_loudly_about_exposure() -> None:
    message = mcp_server.exposure_warning("0.0.0.0", 8765)
    assert message is not None
    assert "0.0.0.0" in message
    assert "--host 127.0.0.1" in message


def test_lan_binding_warns_about_network_reachability() -> None:
    message = mcp_server.exposure_warning("192.168.1.10", 8765)
    assert message is not None
    assert "192.168.1.10" in message
    assert "--host 127.0.0.1" in message


def test_cli_default_http_transport_binds_loopback(monkeypatch) -> None:
    bound: dict[str, object] = {}
    monkeypatch.setattr(
        mcp_server,
        "serve_http",
        lambda host, port: bound.update(host=host, port=port),
    )

    result = runner.invoke(app, ["mcp", "--transport", "http"])

    assert result.exit_code == 0
    assert bound == {"host": LOOPBACK, "port": 8765}
    assert "WARNING" not in plain(result.output)


def test_cli_warns_but_still_starts_when_host_is_wildcard(monkeypatch) -> None:
    bound: dict[str, object] = {}
    monkeypatch.setattr(
        mcp_server,
        "serve_http",
        lambda host, port: bound.update(host=host, port=port),
    )

    result = runner.invoke(app, ["mcp", "--transport", "http", "--host", "0.0.0.0", "--port", "9000"])

    assert result.exit_code == 0
    assert bound == {"host": "0.0.0.0", "port": 9000}
    assert "WARNING" in plain(result.output)
    assert "0.0.0.0" in plain(result.output)


def test_cli_passes_loopback_host_through_without_warning(monkeypatch) -> None:
    bound: dict[str, object] = {}
    monkeypatch.setattr(
        mcp_server,
        "serve_http",
        lambda host, port: bound.update(host=host, port=port),
    )

    result = runner.invoke(app, ["mcp", "--transport", "http", "--host", "127.0.0.1", "--port", "8123"])

    assert result.exit_code == 0
    assert bound == {"host": LOOPBACK, "port": 8123}
    assert "WARNING" not in plain(result.output)


def test_mcp_help_documents_the_host_option() -> None:
    result = runner.invoke(app, ["mcp", "--help"])

    assert result.exit_code == 0
    assert "--host" in plain(result.output)
    assert "127.0.0.1" in plain(result.output)
