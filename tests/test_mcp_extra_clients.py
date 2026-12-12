"""Test new MCP client config paths and backups using temporary profiles."""

from __future__ import annotations

import json

import pytest

from win_dev_doctor import mcp_setup


@pytest.mark.parametrize(
    ("client", "key", "directories"),
    [
        ("windsurf", "mcpServers", (".codeium", "windsurf", "mcp_config.json")),
        ("zed", "context_servers", ("roaming", "Zed", "settings.json")),
        (
            "cline",
            "mcpServers",
            (
                "roaming",
                "Code",
                "User",
                "globalStorage",
                "saoudrizwan.claude-dev",
                "settings",
                "cline_mcp_settings.json",
            ),
        ),
    ],
)
def test_windows_client_preview_and_backup(monkeypatch, tmp_path, client, key, directories) -> None:
    monkeypatch.setattr(mcp_setup.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    original = {
        "theme": "example",
        key: {"existing": {"url": "https://example.invalid/mcp"}},
    }
    path = tmp_path.joinpath(*directories)
    assert mcp_setup.resolve_client_path(client, home=tmp_path) == path
    path.parent.mkdir(parents=True)
    source = json.dumps(original, indent=2)
    if client == "zed":
        source = "// Settings for this editor\n" + source[:-2] + ",\n}\n"
    path.write_text(source, encoding="utf-8")

    assert client in mcp_setup.detect_installed_clients(home=tmp_path, cwd=tmp_path)
    preview = mcp_setup.configure_client(client, home=tmp_path, dry_run=True)
    assert preview.status == "added"
    assert path.read_text(encoding="utf-8") == source
    assert preview.backup_path is None

    result = mcp_setup.configure_client(client, home=tmp_path, dry_run=False)
    assert result.status == "added"
    assert result.backup_path.read_text(encoding="utf-8") == source
    updated = json.loads(path.read_text(encoding="utf-8"))
    assert updated["theme"] == original["theme"]
    assert updated[key]["existing"] == original[key]["existing"]
    assert updated[key]["win-dev-doctor"]["command"] == "uvx"
    if client == "cline":
        assert updated[key]["win-dev-doctor"]["autoApprove"] == []
