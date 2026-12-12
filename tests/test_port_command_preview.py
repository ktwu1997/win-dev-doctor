"""Check local command previews without inspecting actual user process arguments."""

from __future__ import annotations

import json
from types import SimpleNamespace

from rich.console import Console
from typer.testing import CliRunner

from win_dev_doctor.checks import ports
from win_dev_doctor.cli import app


def test_preview_limits_length_and_masks_common_credentials() -> None:
    preview = ports._command_preview(
        ["node", "server.js", "--token", "example hidden token", "--api-key=example-key", "x" * 160]
    )
    assert preview.startswith("node server.js --token <redacted> --api-key=<redacted>")
    assert len(preview) == 120
    assert preview.endswith("…")


def test_access_denied_keeps_the_process_without_a_preview(monkeypatch) -> None:
    def denied():
        raise ports.psutil.AccessDenied(123)

    process = SimpleNamespace(name=lambda: "node.exe", exe=lambda: "node.exe", cmdline=denied)
    monkeypatch.setattr(ports.psutil, "Process", lambda pid: process)
    assert ports._describe_pid(123) == ("node.exe", "node.exe", "", "")


def test_cli_shows_preview_only_in_json_or_verbose_table(monkeypatch) -> None:
    entry = ports.PortEntry(3000, "127.0.0.1", 123, "node.exe", "node.exe", "raw", "node.exe server.js")
    monkeypatch.setattr("win_dev_doctor.cli.list_listening_ports", lambda **options: [entry])
    monkeypatch.setattr("win_dev_doctor.cli.console", Console(width=160, color_system=None))
    runner = CliRunner()
    plain = runner.invoke(app, ["ports"])
    verbose = runner.invoke(app, ["ports", "--verbose"])
    data = runner.invoke(app, ["ports", "--json"])
    assert plain.exit_code == verbose.exit_code == data.exit_code == 0
    assert "server.js" not in plain.output
    assert "node.exe server.js" in verbose.output
    assert json.loads(data.output)[0]["cmdline"] == "node.exe server.js"
